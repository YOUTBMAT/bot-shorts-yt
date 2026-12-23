"""Módulo services.video.composicao (extraído de video_service)."""

import math
import moviepy.audio.fx.all as afx
import os
import random
import time
from PIL import Image
from models.media import FundoInvalidoError
from moviepy.editor import AudioFileClip, CompositeVideoClip, VideoClip, VideoFileClip, concatenate_videoclips
from services.media_service import MEDIA_MAX_TENTATIVAS, MediaManager
from typing import List, Optional, Tuple
from services.video.audio import _carregar_musica_de_fundo, montar_audio_final, normalizar_loudness_arquivo
from services.video.constantes import BROLL_FOLGA_MINIMA_PARA_VARIAR_INICIO, BROLL_MAX_SEGMENTOS, BROLL_SEGMENTO_DURACAO_ALVO, BROLL_SEGMENTO_DURACAO_MINIMA, DEBUG_RENDER, DEBUG_RENDER_DIR, FADE_TIME, MUSICA_PATH, RENDER_BITRATE, RENDER_PRESET, RENDER_THREADS, SAFE_AREA_BOTTOM, SAFE_AREA_SIDE, SAFE_AREA_TOP, VIDEO_SAIDA_PATH
from services.video.depuracao import _debug_aplicar_borda_canvas, _debug_registrar, _debug_registrar_composicao
from services.video.efeitos import _aplicar_fade_video_suave, _aplicar_ken_burns, _aplicar_vinheta, _criar_barra_progresso, _redimensionar_para_vertical
from services.video.legendas import _CACHE_PALAVRAS_RENDERIZADAS, _criar_clips_de_legenda, _estatisticas_cache, _resetar_cache_legendas
from services.video.transcricao import (
    PalavraLegenda,
    _limitar_palavras_a_duracao,
    _mapear_cenas_a_trechos,
    _reagrupar_ate_teto,
    _texto_do_segmento,
    agrupar_palavras_em_blocos,
    transcrever_narracao,
)


def _verificar_fundo_saudavel(clip: VideoFileClip, caminho: str, fracao_preta_maxima: float = 0.25) -> None:
    """Verifica se o vídeo de fundo já chega com uma região de preto sólido
    grande demais.

    Isso NÃO corrige nada — é uma checagem do ARQUIVO DE ENTRADA; reprova o candidato. Vídeos
    processados por ferramentas externas de conversão de proporção (que
    costumam adicionar barras pretas em vez de cortar) chegam com preto já
    embutido nos próprios pixels; nosso Ken Burns/crop então recorta e
    reproduz fielmente essa região preta, porque ela faz parte do conteúdo,
    não é um bug de composição. Sem esse aviso, o único jeito de descobrir
    isso é abrindo o arquivo final publicado e vendo a barra preta.

    Custo: lê e varre 3 linhas de UM frame — desprezível perto do render
    inteiro.
    """
    if not clip.duration:
        return

    frame = clip.get_frame(min(clip.duration / 2, max(0.0, clip.duration - 0.01)))
    altura, largura = frame.shape[:2]

    piores_fracoes = []
    for fracao_y in (0.25, 0.5, 0.75):
        linha = frame[int(altura * fracao_y)]
        pretos = int((linha.mean(axis=1) <= 10).sum())
        piores_fracoes.append(pretos / largura)

    fracao_preta = max(piores_fracoes)
    if fracao_preta > fracao_preta_maxima:
        # Barras pretas embutidas (letterbox) viram frames pretos no vídeo final e
        # reprovam o QA audiovisual: descarta este candidato e tenta o próximo.
        raise FundoInvalidoError(
            f"❌ Vídeo de fundo '{caminho}' tem região preta sólida grande "
            f"(~{fracao_preta * 100:.0f}% da largura); descartado."
        )


def _definir_segmentos_broll(
    pontos_de_corte: List[float], duracao_total: float
) -> List[Tuple[float, float]]:
    """Define os intervalos `[inicio, fim)` de cada trecho de B-roll
    (Fase 4), usando como limites candidatos os MESMOS pontos onde a
    legenda já troca de grupo (`pontos_de_corte`, vindos de
    `agrupar_palavras_em_blocos()`) — assim a troca de vídeo de fundo
    nunca acontece no meio de uma legenda em exibição, sempre exatamente
    onde ela também troca. Os cortes são baseados nos segmentos da
    narração, não em palavras isoladas.

    Agrupa vários limites consecutivos em cada trecho até se aproximar de
    `BROLL_SEGMENTO_DURACAO_ALVO` segundos, nunca deixando um trecho FINAL
    menor que `BROLL_SEGMENTO_DURACAO_MINIMA` sozinho (funde com o
    anterior nesse caso). Se, mesmo assim, sobrarem mais trechos que
    `BROLL_MAX_SEGMENTOS`, funde os pares adjacentes mais curtos até caber
    no teto — sempre preservando os limites de legenda originais.
    """
    limites = sorted(set([0.0, duracao_total] + [t for t in pontos_de_corte if 0 < t < duracao_total]))
    if len(limites) <= 1:
        return [(0.0, duracao_total)]

    segmentos: List[Tuple[float, float]] = []
    inicio_atual = limites[0]
    for limite in limites[1:]:
        duracao_acumulada = limite - inicio_atual
        eh_ultimo_limite = limite == limites[-1]
        if duracao_acumulada >= BROLL_SEGMENTO_DURACAO_ALVO or eh_ultimo_limite:
            segmentos.append((inicio_atual, limite))
            inicio_atual = limite

    # Funde um último trecho remanescente curto demais com o anterior, em
    # vez de deixar um B-roll quase instantâneo no fim do vídeo.
    if len(segmentos) >= 2:
        inicio_ultimo, fim_ultimo = segmentos[-1]
        if fim_ultimo - inicio_ultimo < BROLL_SEGMENTO_DURACAO_MINIMA:
            inicio_penultimo, _fim_penultimo = segmentos[-2]
            segmentos[-2] = (inicio_penultimo, fim_ultimo)
            segmentos.pop()

    if len(segmentos) > BROLL_MAX_SEGMENTOS:
        segmentos = _reagrupar_ate_teto(segmentos, BROLL_MAX_SEGMENTOS)

    return segmentos


def _duracoes_pexels(media_manager: Optional["MediaManager"]) -> dict:
    duracoes = {"busca_selecao_pexels": 0.0, "download_clipes": 0.0}
    if media_manager is None:
        return duracoes

    vistos = set()
    for provider in (
        getattr(media_manager, "provider", None),
        getattr(media_manager, "provider_fallback", None),
    ):
        if provider is None or id(provider) in vistos:
            continue
        vistos.add(id(provider))
        medidas = getattr(provider, "_duracoes_render_s", None)
        if isinstance(medidas, dict):
            for chave in duracoes:
                valor = medidas.get(chave, 0.0)
                if isinstance(valor, (int, float)):
                    duracoes[chave] += valor
    return duracoes


def _preparar_clip_de_fundo(
    caminho: str,
    duracao_alvo: float,
    clips_para_fechar: List,
    media_manager: Optional["MediaManager"] = None,
) -> VideoFileClip:
    """Abre um único vídeo de fundo e o prepara para entrar num trecho de
    B-roll: valida existência/abertura, dá loop se for mais curto que
    `duracao_alvo`, corta para exatamente essa duração (variando o ponto
    inicial quando há folga — Fase 2, item 12: evita sempre usar os
    primeiros segundos do vídeo, tipicamente intro/logo/frame estático) e
    redimensiona para 9:16. Lança `FundoInvalidoError` (nunca deixa uma
    exceção "crua" do MoviePy escapar) para qualquer arquivo
    ausente/corrompido/com duração inválida — o chamador
    (`_montar_fundo_multiplo`) decide o que fazer: descartar e tentar
    outro candidato para o mesmo trecho."""
    if not os.path.exists(caminho):
        raise FundoInvalidoError(f"❌ Vídeo de fundo '{caminho}' não encontrado.")
    try:
        clip = VideoFileClip(caminho)
    except Exception as err:
        raise FundoInvalidoError(f"❌ Vídeo de fundo '{caminho}' corrompido ou ilegível: {err}") from err
    clips_para_fechar.append(clip)

    if not clip.duration or clip.duration <= 0:
        raise FundoInvalidoError(f"❌ Vídeo de fundo '{caminho}' com duração inválida.")

    _verificar_fundo_saudavel(clip, caminho)

    from services import qa_audiovisual as qa

    intervalos_pretos = (
        media_manager.obter_analise_pretos(caminho, clip.duration)
        if media_manager is not None
        else None
    )
    if intervalos_pretos is None:
        intervalos_pretos = qa.detectar_intervalos_pretos(caminho, clip.duration)
        if media_manager is not None:
            media_manager.salvar_analise_pretos(caminho, clip.duration, intervalos_pretos)

    if intervalos_pretos:
        janelas_limpas = _janelas_sem_preto(clip.duration, intervalos_pretos)
        janelas_que_cobrem_trecho = [
            (inicio, fim) for inicio, fim in janelas_limpas if fim - inicio >= duracao_alvo
        ]
        if not janelas_que_cobrem_trecho:
            raise FundoInvalidoError(
                f"❌ Vídeo de fundo '{caminho}' não tem janela limpa de "
                f"{duracao_alvo:.2f}s após margem de 0.2s das regiões pretas."
            )
        inicio_janela, fim_janela = max(
            janelas_que_cobrem_trecho, key=lambda janela: janela[1] - janela[0]
        )
        ponto_inicial = inicio_janela + _escolher_ponto_de_corte_temporal(
            fim_janela - inicio_janela, duracao_alvo
        )
        return _redimensionar_para_vertical(
            clip.subclip(ponto_inicial, ponto_inicial + duracao_alvo)
        )

    if clip.duration < duracao_alvo:
        num_loops = math.ceil(duracao_alvo / clip.duration)
        clip_loop = concatenate_videoclips([clip] * num_loops)
        clips_para_fechar.append(clip_loop)
        clip = clip_loop

    ponto_inicial = _escolher_ponto_de_corte_temporal(clip.duration, duracao_alvo)
    clip = clip.subclip(ponto_inicial, ponto_inicial + duracao_alvo)
    clip = _redimensionar_para_vertical(clip)
    return clip


def _janelas_sem_preto(duracao: float, intervalos_pretos: List[dict]) -> List[Tuple[float, float]]:
    margem = 0.2
    intervalos = sorted(
        (
            max(0.0, float(intervalo["inicio_s"]) - margem),
            min(duracao, float(intervalo["fim_s"]) + margem),
        )
        for intervalo in intervalos_pretos
    )
    mesclados: List[Tuple[float, float]] = []
    for inicio, fim in intervalos:
        if mesclados and inicio <= mesclados[-1][1]:
            mesclados[-1] = (mesclados[-1][0], max(mesclados[-1][1], fim))
        else:
            mesclados.append((inicio, fim))

    limpas: List[Tuple[float, float]] = []
    cursor = 0.0
    for inicio, fim in mesclados:
        if inicio > cursor:
            limpas.append((cursor, inicio))
        cursor = max(cursor, fim)
    if cursor < duracao:
        limpas.append((cursor, duracao))
    return limpas


def _escolher_ponto_de_corte_temporal(duracao_origem: float, duracao_alvo: float) -> float:
    """Decide onde COMEÇAR o corte de `duracao_alvo` segundos dentro de um
    vídeo de origem com `duracao_origem` segundos (Fase 2, item 12).

    Se a folga (origem - alvo) for pequena (< `BROLL_FOLGA_MINIMA_PARA_VARIAR_INICIO`),
    mantém o comportamento de sempre (começa em 0s) — não vale a pena
    arriscar um recorte estranho por uma folga de frações de segundo.

    Se houver folga confortável, sorteia um ponto dentro dela, mas SEMPRE
    reservando uma margem nas duas pontas (mínimo entre metade da folga e
    8% da duração total) para reduzir a chance de cair bem em cima de uma
    transição de corte, logo/marca d'água de abertura ou frame estático
    de encerramento — comuns nos primeiros/últimos segundos de clipes de
    banco de imagens."""
    folga = duracao_origem - duracao_alvo
    if folga <= BROLL_FOLGA_MINIMA_PARA_VARIAR_INICIO:
        return 0.0

    margem = min(folga * 0.5, duracao_origem * 0.08)
    inicio_maximo = max(0.0, folga - margem)
    inicio_minimo = min(margem, inicio_maximo)
    if inicio_maximo <= inicio_minimo:
        return 0.0
    return random.uniform(inicio_minimo, inicio_maximo)


def _montar_fundo_multiplo(
    segmentos: List[Tuple[float, float]],
    caminhos_disponiveis: List[str],
    grupos: List[List["PalavraLegenda"]],
    palavras: List["PalavraLegenda"],
    roteiro_completo: str,
    clips_para_fechar: List,
    media_manager: Optional["MediaManager"],
    cenas_alinhadas: Optional[List[dict]] = None,
) -> Tuple[VideoClip, List[str]]:
    """Monta o fundo dinâmico do vídeo concatenando um B-roll DIFERENTE por
    trecho (Fase 4), reaproveitando o Ken Burns já existente
    (`_aplicar_ken_burns`) DENTRO de cada trecho — cada um ganha seu
    próprio zoom/pan contínuo, então a troca de vídeo já é, por si só, uma
    "cena nova" visualmente, sem precisar de nenhuma transição adicional.

    Fase 2 (B-roll contextual): para cada trecho, primeiro tenta todos os
    candidatos relevantes para o texto REALMENTE narrado naquele trecho
    (`media_manager.escolher_videos_contextuais`, via `_texto_do_segmento`),
    todos testados em ordem antes do pool geral. Só se isso falhar (sem
    `media_manager`, sem candidato contextual, ou todos os candidatos
    contextuais falharem na validação visual) cai para o rodízio pelos
    caminhos em `caminhos_disponiveis` — o mesmo pool de reserva pré-
    buscado pela Fase 4/`escolher_fundo_e_criar_video()`, que continua
    existindo exatamente como antes para garantir que o pipeline nunca
    fique sem fundo só porque a busca contextual não achou nada (item 21
    da Fase 2: resiliência é requisito absoluto). Evita repetir o MESMO
    vídeo do trecho imediatamente anterior sempre que houver mais de uma
    opção disponível.

    Se um vídeo falhar ao abrir para um trecho específico, descarta e
    tenta todos os candidatos contextuais e do pool de reserva antes de
    reaproveitar o ÚLTIMO trecho que funcionou. No primeiro trecho, sem
    nenhum fundo anterior, falha antes do encode se nenhuma fonte fornecer
    um candidato válido.

    Retorna o clip de fundo final (mesma duração da soma dos trechos) e a
    lista de caminhos REALMENTE usados — usada por
    `escolher_fundo_e_criar_video()` para manter a proveniência em memória
    até o vídeo passar pelo QA."""
    # (Fase 2.1.1 → correção B/C) `caminhos_disponiveis` deixou de ser uma
    # pré-condição obrigatória aqui: desde que `escolher_fundo_e_criar_video()`
    # não busca mais o pool de reserva antecipadamente (para não gastar o
    # orçamento global de downloads do Pexels ANTES do B-roll contextual por
    # trecho rodar), este parâmetro pode chegar vazio de propósito. Só é
    # erro fatal de fato se, quando o pool for REALMENTE necessário (algum
    # trecho sem candidato contextual), não houver como buscá-lo (sem
    # `media_manager`) nem nada já disponível — ver a busca lazy dentro do
    # loop abaixo. Quando `media_manager` é None (uso direto em teste/
    # chamada isolada, sem contextual nem forma de buscar sob demanda),
    # mantém a checagem antecipada de antes: nesse caso o chamador PRECISA
    # ter passado o pool pronto.
    if not caminhos_disponiveis and media_manager is None:
        raise FundoInvalidoError("❌ Nenhum vídeo de fundo disponível para montar os B-rolls.")

    pool_de_reserva: List[str] = list(caminhos_disponiveis)
    pool_ja_buscado = bool(caminhos_disponiveis)
    pool_logado = False
    if pool_de_reserva:
        print(f"↩️ Pool de reserva selecionado: {len(pool_de_reserva)} candidato(s): {pool_de_reserva}")
        pool_logado = True

    clips_segmento: List[VideoClip] = []
    caminhos_usados: List[str] = []
    timeline_broll: List[dict] = []
    ultimo_caminho_ok: Optional[str] = None
    indice_pool = 0
    fallback_local_ja_buscado = False
    fila_fallback_local: List[str] = []
    caminhos_fallback_local: set = set()

    for indice_segmento, (inicio, fim) in enumerate(segmentos):
        duracao_segmento = fim - inicio
        if duracao_segmento <= 0:
            continue

        # Pontos de corte LOCAIS (relativos ao início do trecho) para o
        # Ken Burns variar o zoom também dentro de um mesmo B-roll, quando
        # o trecho abrange mais de um grupo de legenda.
        pontos_locais = [
            grupo[0].start - inicio for grupo in grupos if inicio < grupo[0].start < fim
        ]

        texto_trecho = _texto_do_segmento((inicio, fim), palavras) or roteiro_completo
        cena_trecho = _cena_com_maior_sobreposicao((inicio, fim), cenas_alinhadas or [])
        consultas_visuais_en = (
            cena_trecho.get("consultas_visuais_en", []) if cena_trecho else []
        )
        print(
            f"🎞️ B-roll {indice_segmento + 1}/{len(segmentos)}\n"
            f"📝 Texto: \"{texto_trecho[:100]}{'…' if len(texto_trecho) > 100 else ''}\""
        )

        fila_candidatos: List[str] = []
        if media_manager is not None:
            argumentos_consulta = {}
            if consultas_visuais_en:
                argumentos_consulta["consultas_visuais_en"] = consultas_visuais_en
            fila_candidatos = list(media_manager.escolher_videos_contextuais(
                texto=texto_trecho,
                duracao_alvo=duracao_segmento,
                excluir=set(caminhos_usados),
                contexto=roteiro_completo,
                **argumentos_consulta,
            ) or [])
            print(
                f"🎯 Candidatos contextuais selecionados: {len(fila_candidatos)}: "
                f"{fila_candidatos or 'nenhum'}"
            )
            if not fila_candidatos:
                print("⚠️ Nenhum candidato contextual relevante. ↩️ Usando pool de reserva.")

        candidato_ok: Optional[str] = None
        ultima_falha: Optional[Exception] = None
        caminhos_tentados: set = set()

        while candidato_ok is None:
            if fila_candidatos:
                caminho = fila_candidatos.pop(0)
            else:
                if not pool_de_reserva:
                    # Só busca o pool de reserva agora, sob demanda — e só
                    # uma vez por chamada de `_montar_fundo_multiplo()`
                    # (`pool_ja_buscado`), mesmo que vários trechos caiam
                    # aqui: se a primeira busca já veio vazia, tentar de
                    # novo não mudaria nada (mesmo `media_manager`, mesmo
                    # roteiro) e só gastaria chamadas à toa.
                    if not pool_ja_buscado and media_manager is not None:
                        pool_ja_buscado = True
                        print(
                            "↩️ Pool de reserva vazio — buscando fallback agora "
                            "(media_manager.escolher_videos(), sob demanda)."
                        )
                        try:
                            pool_de_reserva = media_manager.escolher_videos(
                                contexto=roteiro_completo, quantidade=BROLL_MAX_SEGMENTOS
                            )
                        except RuntimeError as err:
                            ultima_falha = err
                            pool_de_reserva = []
                        print(
                            f"↩️ Pool de reserva selecionado: {len(pool_de_reserva)} candidato(s): "
                            f"{pool_de_reserva or 'nenhum'}"
                        )
                        pool_logado = True
                    if pool_de_reserva and not pool_logado:
                        print(
                            f"↩️ Pool de reserva selecionado: {len(pool_de_reserva)} candidato(s): "
                            f"{pool_de_reserva}"
                        )
                        pool_logado = True
                candidatos_pool = [
                    item for item in pool_de_reserva
                    if item not in caminhos_tentados and item != ultimo_caminho_ok
                ]
                if not candidatos_pool and ultimo_caminho_ok is None:
                    candidatos_pool = [
                        item for item in pool_de_reserva if item not in caminhos_tentados
                    ]
                if candidatos_pool:
                    caminho = candidatos_pool[indice_pool % len(candidatos_pool)]
                    indice_pool += 1
                else:
                    candidatos_locais = [
                        item for item in fila_fallback_local if item not in caminhos_tentados
                    ]
                    if (
                        not candidatos_locais
                        and ultimo_caminho_ok is None
                        and not fallback_local_ja_buscado
                        and media_manager is not None
                    ):
                        fallback_local_ja_buscado = True
                        print("↩️ Pool geral esgotado; consultando todos os vídeos do provider fallback.")
                        try:
                            fila_fallback_local = media_manager.escolher_videos_fallback(
                                contexto=roteiro_completo
                            )
                        except RuntimeError as err:
                            ultima_falha = err
                            fila_fallback_local = []
                            print(f"⚠️ Falha ao consultar provider fallback local ({err}).")
                        caminhos_fallback_local = set(fila_fallback_local)
                        print(
                            f"↩️ Fallback local selecionado: {len(fila_fallback_local)} candidato(s): "
                            f"{fila_fallback_local or 'nenhum'}"
                        )
                        candidatos_locais = [
                            item for item in fila_fallback_local if item not in caminhos_tentados
                        ]
                    if not candidatos_locais:
                        break
                    caminho = candidatos_locais[0]
                    fila_fallback_local.remove(caminho)

            if caminho in caminhos_tentados:
                continue
            caminhos_tentados.add(caminho)

            try:
                clip_bruto = _preparar_clip_de_fundo(
                    caminho, duracao_segmento, clips_para_fechar, media_manager
                )
            except FundoInvalidoError as err:
                ultima_falha = err
                if media_manager is not None:
                    media_manager.descartar(caminho)
                if caminho in caminhos_fallback_local:
                    print(f"⚠️ Fundo do provider fallback local '{caminho}' rejeitado ({err}).")
                pool_de_reserva = [item for item in pool_de_reserva if item != caminho]
                indice_pool = 0
                print(
                    f"⚠️ B-roll do trecho {indice_segmento + 1}/{len(segmentos)} "
                    f"('{caminho}') falhou ({err}); removido e tentando o próximo candidato."
                )
                continue

            candidato_ok = caminho
            clip_segmento = _aplicar_ken_burns(
                clip_bruto, duracao_segmento, pontos_locais, eh_hook=(indice_segmento == 0)
            )
            clips_para_fechar.append(clip_segmento)
            clips_segmento.append(clip_segmento)
            caminhos_usados.append(caminho)
            timeline_broll.append({
                "trecho": indice_segmento + 1,
                "inicio_s": inicio,
                "fim_s": fim,
                "caminho": caminho,
            })
            ultimo_caminho_ok = caminho

        if candidato_ok is None:
            if ultimo_caminho_ok is None:
                raise FundoInvalidoError(
                    f"❌ Nenhum vídeo de fundo válido para o trecho "
                    f"{indice_segmento + 1}/{len(segmentos)}. Último erro: {ultima_falha}"
                )
            print(
                f"⚠️ Reaproveitando o último B-roll válido ('{ultimo_caminho_ok}') "
                f"para o trecho {indice_segmento + 1}/{len(segmentos)}."
            )
            clip_bruto = _preparar_clip_de_fundo(
                ultimo_caminho_ok, duracao_segmento, clips_para_fechar, media_manager
            )
            clip_segmento = _aplicar_ken_burns(
                clip_bruto, duracao_segmento, pontos_locais, eh_hook=(indice_segmento == 0)
            )
            clips_para_fechar.append(clip_segmento)
            clips_segmento.append(clip_segmento)
            caminhos_usados.append(ultimo_caminho_ok)
            timeline_broll.append({
                "trecho": indice_segmento + 1,
                "inicio_s": inicio,
                "fim_s": fim,
                "caminho": ultimo_caminho_ok,
            })

    if not clips_segmento:
        raise FundoInvalidoError("❌ Nenhum trecho de B-roll pôde ser montado.")

    if len(clips_segmento) == 1:
        fundo_dinamico = clips_segmento[0]
    else:
        fundo_dinamico = concatenate_videoclips(clips_segmento)
        clips_para_fechar.append(fundo_dinamico)

    print(f"🎞️ Fundo montado com {len(clips_segmento)} trecho(s) de B-roll.")
    if media_manager is not None:
        media_manager.timeline_broll = timeline_broll
    return fundo_dinamico, caminhos_usados


def _cena_com_maior_sobreposicao(
    segmento: Tuple[float, float], cenas_alinhadas: List[dict]
) -> Optional[dict]:
    """Escolhe a cena que cobre a maior parte do trecho de B-roll."""
    if not cenas_alinhadas:
        return None
    inicio, fim = segmento
    sobreposicao = lambda cena: max(
        0.0,
        min(fim, cena["fim_s"]) - max(inicio, cena["inicio_s"]),
    )
    melhor = max(
        cenas_alinhadas,
        key=sobreposicao,
    )
    if sobreposicao(melhor) > 0:
        return melhor
    meio = (inicio + fim) / 2
    return min(
        cenas_alinhadas,
        key=lambda cena: min(abs(meio - cena["inicio_s"]), abs(meio - cena["fim_s"])),
    )


def escolher_fundo_e_criar_video(
    roteiro: str,
    caminho_audio: str,
    media_manager: MediaManager,
    cenas: Optional[List[dict]] = None,
) -> str:
    """Renderiza com mídia contextual e deixa o histórico pendente para o QA."""
    ultimo_erro: Optional[Exception] = None

    for tentativa in range(1, MEDIA_MAX_TENTATIVAS + 1):
        try:
            argumentos = {"media_manager": media_manager}
            if cenas:
                argumentos["cenas"] = cenas
            caminho_saida, caminhos_usados = criar_video(
                roteiro, caminho_audio, [], **argumentos
            )
        except FundoInvalidoError as err:
            ultimo_erro = err
            print(
                f"⚠️ Nenhum fundo candidato funcionou durante a renderização ({err}); "
                f"tentativa {tentativa}/{MEDIA_MAX_TENTATIVAS}."
            )
        else:
            media_manager.registrar_usos_pendentes(caminhos_usados)
            return caminho_saida

    raise RuntimeError(
        f"❌ Nenhum vídeo de fundo funcionou após {MEDIA_MAX_TENTATIVAS} tentativas. "
        f"Último erro: {ultimo_erro}"
    )


def criar_video(
    roteiro_completo: str,
    caminho_audio: str,
    caminhos_video_fundo: List[str],
    caminho_saida: str = VIDEO_SAIDA_PATH,
    media_manager: Optional["MediaManager"] = None,
    cenas: Optional[List[dict]] = None,
) -> Tuple[str, List[str]]:
    """Monta o vídeo final: fundo dinâmico com MÚLTIPLOS B-rolls (Fase 4 —
    um vídeo diferente por trecho da narração, cada um com seu próprio Ken
    Burns; Fase 2 — cada trecho busca B-roll relevante ao texto REALMENTE
    narrado ali, via `media_manager`), legendas, barra de progresso,
    vinheta e fades, cortado em 9:16.

    `caminhos_video_fundo` é o POOL DE RESERVA (Fase 4/Fase 2): candidatos
    já escolhidos/validados por `escolher_fundo_e_criar_video()` a partir
    do roteiro inteiro, usados como fallback quando a busca contextual por
    trecho (Fase 2, via `media_manager`) não encontra nada relevante para
    aquele trecho especificamente — nunca a fonte primária quando
    `media_manager` está disponível. A quantidade de B-rolls REALMENTE
    usados depende da duração da narração (ver `_definir_segmentos_broll()`)
    e pode ser menor que `len(caminhos_video_fundo)` (sobra não é
    desperdiçada, só não é necessária) ou reaproveitar algum candidato
    mais de uma vez (se a narração tiver mais trechos que vídeos
    disponíveis).

    Retorna `(caminho_do_arquivo_final, caminhos_de_fundo_realmente_usados)`
    — o segundo item é mantido em memória até o QA aprovar o vídeo.
    """
    print("🎬 [3/4] Montando vídeo final com legendas dinâmicas e design pro...")

    # Referências guardadas à parte para garantir o fechamento de todos os
    # clips abertos, mesmo em caso de erro no meio do processo.
    clips_para_fechar: List = []
    inicio_render_total = time.perf_counter()
    duracoes_pexels_iniciais = _duracoes_pexels(media_manager)
    duracao_transcricao = 0.0

    try:
        clip_audio = AudioFileClip(caminho_audio)
        clips_para_fechar.append(clip_audio)

        duracao_final = clip_audio.duration

        if not duracao_final or duracao_final <= 0:
            raise ValueError(
                f"Narração com duração inválida ({duracao_final}s) — "
                f"verifique se '{caminho_audio}' foi gerado corretamente."
            )

        clip_musica = _carregar_musica_de_fundo(MUSICA_PATH, duracao_final)
        if clip_musica is not None:
            clips_para_fechar.append(clip_musica)

        audio_final = montar_audio_final(clip_audio, clip_musica)
        clips_para_fechar.append(audio_final)

        # Transcreve a narração (sempre a voz limpa, antes da mixagem com
        # música) e agrupa as palavras em blocos de legenda sincronizados
        # ANTES de montar o fundo: os mesmos limites de grupo
        # (`pontos_de_corte`) definem tanto onde a legenda troca quanto
        # onde o B-roll troca (Fase 4) — nunca uma troca de vídeo no meio
        # de uma legenda em exibição.
        _resetar_cache_legendas()
        inicio_transcricao = time.perf_counter()
        try:
            palavras = transcrever_narracao(caminho_audio)
        finally:
            duracao_transcricao = time.perf_counter() - inicio_transcricao
        palavras, _quantidade_ajustada = _limitar_palavras_a_duracao(palavras, duracao_final)
        if _quantidade_ajustada:
            print(
                f"⚠️ {_quantidade_ajustada} palavra(s) com timestamp além da duração real "
                f"do áudio ({duracao_final:.2f}s) foram ajustadas/descartadas."
            )
        grupos = agrupar_palavras_em_blocos(palavras)
        cenas_alinhadas = _mapear_cenas_a_trechos(cenas or [], palavras)
        from services.qa_audiovisual import verificar_sincronia
        erros_sync = verificar_sincronia([(p.start, p.end) for p in palavras], duracao_final)
        if erros_sync:
            raise RuntimeError("❌ Legendas dessincronizadas: " + "; ".join(erros_sync[:5]))
        pontos_de_corte = [grupo[0].start for grupo in grupos]

        segmentos = _definir_segmentos_broll(pontos_de_corte, duracao_final)
        print(
            f"🎞️ {len(segmentos)} trecho(s) de B-roll planejado(s) para "
            f"{duracao_final:.1f}s (de até {len(caminhos_video_fundo)} vídeo(s) candidato(s))."
        )

        # Fundo dinâmico: um B-roll por trecho (Fase 4), cada um com zoom
        # lento contínuo + variação de zoom a cada grupo de legenda + leve
        # pan, sempre dentro dos limites da imagem (sem bordas pretas).
        # Fase 2: cada trecho busca B-roll relevante ao texto REALMENTE
        # narrado ali (`palavras`), com o pool `caminhos_video_fundo`
        # (pré-buscado a partir do roteiro inteiro) como reserva.
        fundo_dinamico, caminhos_usados = _montar_fundo_multiplo(
            segmentos,
            caminhos_video_fundo,
            grupos,
            palavras,
            roteiro_completo,
            clips_para_fechar,
            media_manager,
            cenas_alinhadas,
        )
        _debug_registrar("05_ken_burns", fundo_dinamico)

        fundo_com_vinheta = _aplicar_vinheta(fundo_dinamico)
        largura_final, altura_final = fundo_com_vinheta.size
        _debug_registrar("06_vinheta", fundo_com_vinheta)

        # Verificação estrutural (custo de alguns frames — 1 por trecho de
        # B-roll —, desprezível perto do render inteiro): confirma que o
        # fundo realmente preenche 100% do canvas em CADA trecho, não só no
        # meio do vídeo. Isso não "esconde" um eventual bug de tamanho —
        # pelo contrário, faz a renderização falhar alto e claro, com a
        # causa e o trecho exatos, em vez de estourar minutos depois dentro
        # de `write_videofile()` com um `operands could not be broadcast
        # together` genérico (a causa raiz encontrada na auditoria: um
        # único ponto de amostragem no meio do vídeo só cobria o PRIMEIRO
        # trecho de B-roll, deixando inconsistências em trechos
        # posteriores passarem despercebidas até o render de verdade).
        for _indice_seg, (_inicio_seg, _fim_seg) in enumerate(segmentos):
            _t_amostra = min((_inicio_seg + _fim_seg) / 2, duracao_final - 0.01)
            _t_amostra = max(0.0, _t_amostra)
            _frame_teste = fundo_com_vinheta.get_frame(_t_amostra)
            _altura_real, _largura_real = _frame_teste.shape[:2]
            if (_largura_real, _altura_real) != (largura_final, altura_final):
                raise RuntimeError(
                    f"❌ Inconsistência de tamanho no fundo do vídeo: o trecho de "
                    f"B-roll {_indice_seg + 1}/{len(segmentos)} (t={_t_amostra:.2f}s) "
                    f"tem {_largura_real}x{_altura_real}px, mas o canvas esperado é "
                    f"{largura_final}x{altura_final}px. Isso indicaria uma regressão "
                    f"em `_redimensionar_para_vertical()`/`_aplicar_ken_burns()` — "
                    f"pare e investigue antes de publicar."
                )

        text_clips = _criar_clips_de_legenda(grupos, largura_final, altura_final)
        clips_para_fechar.extend(text_clips)
        if DEBUG_RENDER and text_clips:
            # Legendas variam ao longo do vídeo (cada grupo é um clip
            # diferente, com seu próprio intervalo de tempo); registra o
            # primeiro grupo como amostra representativa da etapa.
            _debug_registrar("07_legendas", text_clips[0])

        barra_progresso = _criar_barra_progresso(largura_final, duracao_final)
        clips_para_fechar.append(barra_progresso)

        # Segunda verificação estrutural (defesa em profundidade): confirma
        # que NENHUM subclipe (legenda, barra) se estende além da duração
        # real do áudio. Essa é exatamente a classe de bug encontrada e
        # corrigida nesta rodada — timestamps de transcrição que ultrapassam
        # a duração real faziam o CompositeVideoClip final "esticar" além do
        # fundo, sobrando tela preta no final. `_limitar_palavras_a_duracao`
        # já corrige isso na fonte; esta verificação existe para pegar
        # qualquer regressão futura (nesta função ou em qualquer nova
        # funcionalidade) antes que ela vire um vídeo publicado quebrado.
        _tolerancia_duracao = 0.05
        for _clip_verificado in [fundo_com_vinheta, barra_progresso] + text_clips:
            _fim_clip = (getattr(_clip_verificado, "start", 0.0) or 0.0) + _clip_verificado.duration
            if _fim_clip > duracao_final + _tolerancia_duracao:
                raise RuntimeError(
                    f"❌ Inconsistência de duração: um subclipe (tipo "
                    f"{type(_clip_verificado).__name__}) termina em {_fim_clip:.2f}s, além "
                    f"da duração real do áudio ({duracao_final:.2f}s). Isso faria o vídeo "
                    f"final mostrar tela preta no trecho excedente — pare e investigue "
                    f"antes de publicar."
                )
        _debug_registrar("08_barra_progresso", barra_progresso)

        total_tiles = len(_CACHE_PALAVRAS_RENDERIZADAS)
        total_consultas = _estatisticas_cache["acertos"] + _estatisticas_cache["faltas"]
        taxa_cache = (_estatisticas_cache["acertos"] / total_consultas * 100) if total_consultas else 0.0
        print(f"✨ {len(palavras)} animações")
        print(f"⚡ Cache reutilizado: {taxa_cache:.0f}% ({total_tiles} tiles únicos renderizados)")
        print(
            "🎨 Visual\n"
            f"- resolução: {largura_final}x{altura_final}\n"
            f"- legendas: OK ({len(grupos)} grupo(s))\n"
            f"- safe area: OK (topo {SAFE_AREA_TOP:.0%} / base {SAFE_AREA_BOTTOM:.0%} / lateral {SAFE_AREA_SIDE:.0%})\n"
            f"- B-roll: {len(segmentos)} cena(s)\n"
            f"- animações: {len(palavras)}"
        )

        video_final = CompositeVideoClip(
            [fundo_com_vinheta] + text_clips + [barra_progresso],
            size=(largura_final, altura_final),
        )
        clips_para_fechar.append(video_final)
        _debug_registrar_composicao("09_composite_final", video_final)

        # Abertura e fechamento suaves — aplicados tanto no vídeo quanto no
        # áudio, para que a mixagem não corte abruptamente enquanto a tela
        # já está escurecendo (bug encontrado em auditoria: antes, apenas o
        # vídeo tinha fade, e o áudio continuava no volume máximo até o
        # último frame).
        video_final = _aplicar_fade_video_suave(video_final, FADE_TIME)
        audio_final = afx.audio_fadein(audio_final, FADE_TIME)
        audio_final = afx.audio_fadeout(audio_final, FADE_TIME)
        video_final = video_final.set_audio(audio_final)
        _debug_registrar("10_antes_do_write_videofile", video_final)

        if DEBUG_RENDER:
            # Desenha uma borda vermelha diretamente nos pixels do frame,
            # exatamente nas bordas do canvas que o MoviePy acredita que o
            # vídeo tem — não é um overlay: se o conteúdo real não chegar
            # até a borda vermelha, o preto "sobrando" fica visualmente
            # isolado entre o conteúdo e a moldura, mostrando exatamente
            # onde o problema está.
            os.makedirs(DEBUG_RENDER_DIR, exist_ok=True)
            _clip_com_borda = _debug_aplicar_borda_canvas(video_final)
            _caminho_borda = os.path.join(DEBUG_RENDER_DIR, "11_com_borda_vermelha.png")
            Image.fromarray(_clip_com_borda.get_frame(video_final.duration / 2)).save(_caminho_borda)
            print(f"🔍 [DEBUG_RENDER] frame com borda vermelha salvo em: {_caminho_borda}")

        print("⏳ Renderizando vídeo...")
        inicio_render = time.perf_counter()
        video_final.write_videofile(
            caminho_saida,
            codec="libx264",
            audio_codec="aac",
            preset=RENDER_PRESET,
            bitrate=RENDER_BITRATE,
            threads=RENDER_THREADS,
            logger=None,
        )
        normalizar_loudness_arquivo(caminho_saida)
        print(f"🎬 Render concluído em {time.perf_counter() - inicio_render:.2f}s")

        return caminho_saida, caminhos_usados

    finally:
        # Libera todos os recursos abertos, evitando processos/arquivos presos.
        for clip in reversed(clips_para_fechar):
            try:
                clip.close()
            except Exception:
                pass  # nunca deixa um erro de limpeza mascarar o erro original
        duracoes_render = getattr(media_manager, "duracoes_render_s", None)
        if isinstance(duracoes_render, dict):
            duracoes_pexels_finais = _duracoes_pexels(media_manager)
            duracao_busca = max(
                0.0,
                duracoes_pexels_finais["busca_selecao_pexels"]
                - duracoes_pexels_iniciais["busca_selecao_pexels"],
            )
            duracao_download = max(
                0.0,
                duracoes_pexels_finais["download_clipes"]
                - duracoes_pexels_iniciais["download_clipes"],
            )
            duracoes_render["busca_selecao_pexels"] += duracao_busca
            duracoes_render["download_clipes"] += duracao_download
            duracoes_render["transcricao_whisper"] += duracao_transcricao
            duracoes_render["composicao_encode"] += max(
                0.0,
                time.perf_counter()
                - inicio_render_total
                - duracao_busca
                - duracao_download
                - duracao_transcricao,
            )
