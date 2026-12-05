"""Módulo services.video.legendas (extraído de video_service)."""

import math
import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont
from moviepy.editor import VideoClip
from services.media_service import PALAVRAS_INSEPARAVEIS
from typing import Dict, List, Optional, Tuple
from services.video.constantes import ACTIVE_COLOR, DURACAO_MINIMA_SEGURANCA, HOOK_ANIM_SCALE_START, HOOK_ZOOM_PUNCH, HOOK_ZOOM_PUNCH_DURATION, LEGEND_ANIM_IN_DURATION, LEGEND_ANIM_OUT_DURATION, LEGEND_ANIM_SCALE_START, LEGEND_FONT_SIZE, LEGEND_LINE_SPACING, LEGEND_SHADOW_OFFSET, LEGEND_SHADOW_OPACITY, LEGEND_WIDTH_FRACTION, LEGEND_WORD_SPACING, NORMAL_COLOR, POP_DURATION, POP_SCALE, SAFE_AREA_BOTTOM, SAFE_AREA_TOP, STROKE_COLOR, STROKE_WIDTH
from services.video.transcricao import PalavraLegenda, _normalizar_palavra


def _ease_suave(x: float) -> float:
    """Curva de suavização (smoothstep clássico: 3x²-2x³).

    Mapeia [0,1] -> [0,1], mas com velocidade zero nas duas pontas — dá uma
    sensação de aceleração/desaceleração suave em vez de velocidade
    constante. Custo desprezível (duas multiplicações), usada no Ken Burns
    e no fade do vídeo para uma sensação mais "editada à mão".
    """
    x = 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)
    return x * x * (3.0 - 2.0 * x)


def _progresso_punch_hook(t: float, eh_hook: bool) -> float:
    """Calcula o "punch" de zoom extra (Fase 3, item 8 — hook) somado ao
    fator de zoom normal do Ken Burns, só para `eh_hook=True` e só dentro
    dos primeiros `HOOK_ZOOM_PUNCH_DURATION` segundos do trecho.

    Decai suavemente (`_ease_suave`) de `HOOK_ZOOM_PUNCH - 1.0` até 0 — uma
    entrada rápida e visualmente forte que se resolve no Ken Burns
    contínuo normal, em vez de um zoom constante o vídeo inteiro. Fora
    dessa janela (ou quando `eh_hook=False`), o retorno é sempre 0.0 e o
    Ken Burns se comporta exatamente como antes.
    """
    if not eh_hook or t >= HOOK_ZOOM_PUNCH_DURATION or t < 0:
        return 0.0
    progresso_restante = 1.0 - _ease_suave(t / HOOK_ZOOM_PUNCH_DURATION)
    return (HOOK_ZOOM_PUNCH - 1.0) * progresso_restante


def _fator_entrada_saida_grupo(t: float, duracao_grupo: float, eh_hook: bool) -> Tuple[float, float]:
    """Calcula (escala, opacidade) da animação de entrada/saída de UM grupo
    de legenda (Fase 3, item 7), em função do tempo relativo `t` (0 =
    início do grupo) e da duração total do grupo em tela.

    Entrada: fade + "scale-in" suave (escala inicial menor, sobe até 100%
    junto com a opacidade) — mais pronunciada no hook
    (`HOOK_ANIM_SCALE_START` < `LEGEND_ANIM_SCALE_START`), conforme pedido
    no item 8 (tratamento especial dos primeiros segundos). Saída: só
    fade (a escala permanece 100%) — encolher na saída lê como "erro de
    render" mais do que como uma transição intencional. Fora das duas
    janelas, devolve (1.0, 1.0): nenhum custo extra por frame no meio da
    exibição do grupo, que é a maior parte do tempo.
    """
    escala_inicial = HOOK_ANIM_SCALE_START if eh_hook else LEGEND_ANIM_SCALE_START

    if t < LEGEND_ANIM_IN_DURATION:
        progresso = _ease_suave(max(0.0, t) / LEGEND_ANIM_IN_DURATION)
        escala = escala_inicial + (1.0 - escala_inicial) * progresso
        return escala, progresso

    tempo_restante = duracao_grupo - t
    if tempo_restante < LEGEND_ANIM_OUT_DURATION:
        progresso = _ease_suave(max(0.0, tempo_restante) / LEGEND_ANIM_OUT_DURATION)
        return 1.0, progresso

    return 1.0, 1.0


# ---------------------------------------------------------------------------
# 3.1 CACHE E RENDERIZAÇÃO DE PALAVRAS (etapas 5, 6 e 9)
# ---------------------------------------------------------------------------
# Cada combinação única de (texto da palavra, estilo) é renderizada via
# Pillow APENAS UMA VEZ por execução do bot e fica guardada
# aqui. Como palavras curtas ("que", "de", "não"...) se repetem muito em
# português, isso reduz bastante o número de renderizações de texto.
_CACHE_PALAVRAS_RENDERIZADAS: Dict[Tuple[str, str], Tuple[np.ndarray, np.ndarray]] = {}


_estatisticas_cache = {"acertos": 0, "faltas": 0}


def _resetar_cache_legendas() -> None:
    """Limpa o cache de tiles de palavras (chamado uma vez por vídeo)."""
    _CACHE_PALAVRAS_RENDERIZADAS.clear()
    _estatisticas_cache["acertos"] = 0
    _estatisticas_cache["faltas"] = 0


_CAMINHOS_FONTE: Tuple[str, ...] = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "DejaVuSans-Bold.ttf",
)


def _carregar_fonte(tamanho: int) -> ImageFont.ImageFont:
    """Carrega a fonte das legendas (DejaVu Bold; arial no Windows; padrão do Pillow como último recurso)."""
    for caminho in _CAMINHOS_FONTE:
        try:
            return ImageFont.truetype(caminho, tamanho)
        except OSError:
            continue
    return ImageFont.load_default(size=tamanho)


def _renderizar_texto_pillow(
    texto: str, cor: str, stroke_cor: Optional[str] = None, stroke_largura: int = 0
) -> Tuple[np.ndarray, np.ndarray]:
    """Desenha `texto` com Pillow e devolve (rgb uint8 HxWx3, alpha float32 HxW em 0..1)."""
    fonte = _carregar_fonte(LEGEND_FONT_SIZE)
    margem = stroke_largura + 2
    ascent, descent = fonte.getmetrics()
    largura = int(math.ceil(fonte.getlength(texto))) + 2 * margem
    altura = ascent + descent + 2 * margem
    base_rgb = ImageColor.getrgb(cor)
    imagem = Image.new("RGBA", (largura, altura), (*base_rgb, 0))
    ImageDraw.Draw(imagem).text(
        (margem, margem), texto, font=fonte, fill=cor,
        stroke_width=stroke_largura, stroke_fill=stroke_cor,
    )
    dados = np.asarray(imagem)
    return dados[..., :3].copy(), dados[..., 3].astype(np.float32) / 255.0


def _colar_tile(
    canvas_rgb: np.ndarray,
    canvas_alpha: np.ndarray,
    tile_rgb: np.ndarray,
    tile_alpha: np.ndarray,
    x: int,
    y: int,
) -> None:
    """Cola (com alpha blending) um tile de imagem sobre um canvas, in-place."""
    altura_canvas, largura_canvas = canvas_alpha.shape
    h, w = tile_alpha.shape
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + w, largura_canvas), min(y + h, altura_canvas)
    if x1 <= x0 or y1 <= y0:
        return  # tile cai inteiramente fora do canvas

    tx0, ty0 = x0 - x, y0 - y
    tx1, ty1 = tx0 + (x1 - x0), ty0 + (y1 - y0)

    alpha_fatia = tile_alpha[ty0:ty1, tx0:tx1][..., np.newaxis]
    canvas_rgb[y0:y1, x0:x1] = (
        tile_rgb[ty0:ty1, tx0:tx1] * alpha_fatia + canvas_rgb[y0:y1, x0:x1] * (1 - alpha_fatia)
    ).astype(np.uint8)
    canvas_alpha[y0:y1, x0:x1] = np.maximum(
        canvas_alpha[y0:y1, x0:x1], tile_alpha[ty0:ty1, tx0:tx1]
    )


def _obter_tile_palavra(texto: str, estilo: str) -> Tuple[np.ndarray, np.ndarray]:
    """Renderiza (ou reaproveita do cache) o tile pronto de uma palavra.

    `estilo` é "normal" (branca) ou "ativa" (amarela, com contorno preto e
    sombra discreta) — os dois únicos estilos definidos na etapa 5.
    """
    chave = (texto, estilo)
    tile_em_cache = _CACHE_PALAVRAS_RENDERIZADAS.get(chave)
    if tile_em_cache is not None:
        _estatisticas_cache["acertos"] += 1
        return tile_em_cache

    _estatisticas_cache["faltas"] += 1

    try:
        if estilo == "ativa":
            texto_rgb, texto_alpha = _renderizar_texto_pillow(
                texto, ACTIVE_COLOR, STROKE_COLOR, max(1, STROKE_WIDTH - 1)
            )
            sombra_rgb, sombra_alpha = _renderizar_texto_pillow(texto, "black")
            sombra_alpha = sombra_alpha * LEGEND_SHADOW_OPACITY

            largura = max(texto_alpha.shape[1], sombra_alpha.shape[1] + LEGEND_SHADOW_OFFSET[0])
            altura = max(texto_alpha.shape[0], sombra_alpha.shape[0] + LEGEND_SHADOW_OFFSET[1])
            canvas_rgb = np.zeros((altura, largura, 3), dtype=np.uint8)
            canvas_alpha = np.zeros((altura, largura), dtype=np.float32)
            _colar_tile(canvas_rgb, canvas_alpha, sombra_rgb, sombra_alpha, *LEGEND_SHADOW_OFFSET)
            _colar_tile(canvas_rgb, canvas_alpha, texto_rgb, texto_alpha, 0, 0)
            resultado = (canvas_rgb, canvas_alpha)
        else:
            resultado = _renderizar_texto_pillow(texto, NORMAL_COLOR)
    except Exception as err:
        raise RuntimeError(
            f"❌ Falha ao renderizar o texto da legenda ('{texto}') com Pillow. Erro original: {err}"
        ) from err

    _CACHE_PALAVRAS_RENDERIZADAS[chave] = resultado
    return resultado


def _escalar_tile(tile_rgb: np.ndarray, tile_alpha: np.ndarray, fator: float) -> Tuple[np.ndarray, np.ndarray]:
    """Redimensiona um tile já renderizado — usado só no "pop" da palavra
    ativa, evitando ter que re-renderizar texto a cada
    quadro da animação (o cache guarda somente a versão em 100%)."""
    if abs(fator - 1.0) < 1e-3:
        return tile_rgb, tile_alpha

    altura, largura = tile_alpha.shape
    nova_largura = max(1, round(largura * fator))
    nova_altura = max(1, round(altura * fator))

    img_rgb = Image.fromarray(tile_rgb).resize((nova_largura, nova_altura), Image.BILINEAR)
    img_alpha = Image.fromarray((tile_alpha * 255).astype(np.uint8)).resize((nova_largura, nova_altura), Image.BILINEAR)
    return np.array(img_rgb), np.array(img_alpha).astype(np.float32) / 255.0


# ---------------------------------------------------------------------------
# 3.2 AGRUPAMENTO VISUAL E ANIMAÇÃO (etapas 3, 4, 6 e 7)
# ---------------------------------------------------------------------------
def _calcular_layout_grupo(
    grupo: List[PalavraLegenda], largura_maxima: int
) -> Tuple[List[List[Tuple[PalavraLegenda, int, int]]], int, int]:
    """Calcula a posição (x, y) central de cada palavra dentro do grupo.

    O layout é calculado UMA ÚNICA VEZ por grupo, usando a largura da
    palavra no estilo "normal" — por isso a posição de cada palavra não se
    move quando ela fica ativa (mesmo com o "pop"), o que evita o efeito de
    legenda "pulando" (etapa 7). Só quebra em mais de uma linha se o grupo
    realmente não couber na largura disponível, e evita quebrar logo depois
    de um artigo/preposição isolado.
    """
    larguras: Dict[int, int] = {}
    altura_linha = 0
    for palavra in grupo:
        _, alpha = _obter_tile_palavra(palavra.palavra, "normal")
        larguras[palavra.index] = alpha.shape[1]
        altura_linha = max(altura_linha, alpha.shape[0])

    linhas: List[List[PalavraLegenda]] = [[]]
    largura_linha_atual = 0

    for palavra in grupo:
        largura_palavra = larguras[palavra.index]
        espaco = LEGEND_WORD_SPACING if linhas[-1] else 0
        cabe_na_linha = largura_linha_atual + espaco + largura_palavra <= largura_maxima

        anterior_insep = (
            linhas[-1] and _normalizar_palavra(linhas[-1][-1].palavra) in PALAVRAS_INSEPARAVEIS
        )

        if linhas[-1] and not cabe_na_linha and not anterior_insep:
            linhas.append([])
            largura_linha_atual = 0
            espaco = 0

        linhas[-1].append(palavra)
        largura_linha_atual += espaco + largura_palavra

    layout: List[List[Tuple[PalavraLegenda, int, int]]] = []
    for indice_linha, linha in enumerate(linhas):
        largura_total = sum(larguras[p.index] for p in linha) + LEGEND_WORD_SPACING * (len(linha) - 1)
        x = (largura_maxima - largura_total) // 2
        cy = indice_linha * (altura_linha + LEGEND_LINE_SPACING) + altura_linha // 2
        posicoes = []
        for palavra in linha:
            largura_palavra = larguras[palavra.index]
            cx = x + largura_palavra // 2
            posicoes.append((palavra, cx, cy))
            x += largura_palavra + LEGEND_WORD_SPACING
        layout.append(posicoes)

    return layout, altura_linha, len(linhas)


def _desenhar_grupo(
    frame: np.ndarray,
    alpha: np.ndarray,
    layout: List[List[Tuple[PalavraLegenda, int, int]]],
    t_abs: float,
) -> None:
    """Desenha, num instante absoluto `t_abs`, todas as palavras do grupo.

    Cada palavra fica "ativa" (amarela) assim que é pronunciada e permanece
    assim pelo resto da exibição do grupo — só uma palavra muda de estilo
    a cada transição (etapa 4), e o "pop" (100% -> 108% -> 100%) toca uma
    única vez, exatamente quando a palavra se torna ativa (etapa 6).
    """
    for linha in layout:
        for palavra, cx, cy in linha:
            estilo = "ativa" if t_abs >= palavra.start else "normal"
            tile_rgb, tile_alpha = _obter_tile_palavra(palavra.palavra, estilo)

            if palavra.start <= t_abs <= palavra.start + POP_DURATION:
                progresso = (t_abs - palavra.start) / POP_DURATION
                fator = 1.0 + (POP_SCALE - 1.0) * math.sin(min(progresso, 1.0) * math.pi)
                tile_rgb, tile_alpha = _escalar_tile(tile_rgb, tile_alpha, fator)

            h, w = tile_alpha.shape
            x, y = cx - w // 2, cy - h // 2
            _colar_tile(frame, alpha, tile_rgb, tile_alpha, x, y)


def _construir_clip_grupo(
    grupo: List[PalavraLegenda], largura_video: int, altura_video: int, eh_hook: bool = False
) -> VideoClip:
    """Constrói UM único VideoClip dinâmico para o grupo inteiro.

    Em vez de empilhar vários TextClips (um por palavra por estado), o
    grupo inteiro vira um único clip cujo `make_frame` compõe os tiles já
    cacheados a cada quadro — poucos objetos MoviePy na composição final,
    menos overhead de renderização.

    `eh_hook=True` (Fase 3, item 8) só afeta o PRIMEIRO grupo do vídeo: a
    animação de entrada usa `HOOK_ANIM_SCALE_START` em vez de
    `LEGEND_ANIM_SCALE_START` — ver `_fator_entrada_saida_grupo()`.
    """
    largura_maxima = int(largura_video * LEGEND_WIDTH_FRACTION)
    layout, altura_linha, num_linhas = _calcular_layout_grupo(grupo, largura_maxima)
    altura_total = num_linhas * altura_linha + (num_linhas - 1) * LEGEND_LINE_SPACING

    inicio_grupo = grupo[0].start
    duracao_grupo = max(grupo[-1].end - inicio_grupo, DURACAO_MINIMA_SEGURANCA)

    # OTIMIZAÇÃO (gargalo real encontrado em auditoria): o MoviePy, ao
    # compor este clip sobre o vídeo (`blit_on`), chama `get_frame(t)` e
    # `mask.get_frame(t)` SEPARADAMENTE para o mesmo instante `t` — sem
    # cache, `_desenhar_grupo` (com todos os lookups de tile e o resize do
    # "pop") rodaria DUAS VEZES por frame, para cada grupo, durante o vídeo
    # inteiro. A geração de frames do MoviePy é sequencial (confirmado no
    # código-fonte: `ffmpeg_write_video` usa um `for t, frame in
    # clip.iter_frames(...)` de thread única), então um cache de 1 slot por
    # grupo é seguro e elimina o recálculo duplicado sem mudar o resultado
    # visual (a função `blit()` do MoviePy só LÊ os arrays, nunca os muta).
    ultimo_t: Optional[float] = None
    ultimo_frame: Optional[np.ndarray] = None
    ultimo_alpha: Optional[np.ndarray] = None

    def _obter_quadro_do_grupo(t: float) -> Tuple[np.ndarray, np.ndarray]:
        nonlocal ultimo_t, ultimo_frame, ultimo_alpha
        if ultimo_t != t:
            t_abs = inicio_grupo + t
            frame = np.zeros((altura_total, largura_maxima, 3), dtype=np.uint8)
            alpha = np.zeros((altura_total, largura_maxima), dtype=np.float32)
            _desenhar_grupo(frame, alpha, layout, t_abs)

            # Animação de entrada/saída do grupo inteiro (Fase 3, item 7):
            # fade + scale-in centralizado no próprio canvas do grupo, sem
            # mexer no layout/posição das palavras (que continua fixo,
            # calculado uma única vez em `_calcular_layout_grupo`). Fora
            # das janelas de entrada/saída, `escala == opacidade == 1.0` e
            # o custo extra é só a checagem — nenhum resize/blend a mais.
            escala, opacidade = _fator_entrada_saida_grupo(t, duracao_grupo, eh_hook)
            if escala < 0.999 or opacidade < 0.999:
                frame_escalado, alpha_escalado = _escalar_tile(frame, alpha, escala)
                frame = np.zeros_like(frame)
                alpha = np.zeros_like(alpha)
                h_s, w_s = alpha_escalado.shape
                x_off = (largura_maxima - w_s) // 2
                y_off = (altura_total - h_s) // 2
                _colar_tile(frame, alpha, frame_escalado, alpha_escalado, x_off, y_off)
                if opacidade < 1.0:
                    alpha = alpha * opacidade

            ultimo_t = t
            ultimo_frame = frame
            ultimo_alpha = alpha
        assert ultimo_frame is not None and ultimo_alpha is not None
        return ultimo_frame, ultimo_alpha

    def make_frame(t: float) -> np.ndarray:
        frame, _ = _obter_quadro_do_grupo(t)
        return frame

    def make_mask(t: float) -> np.ndarray:
        _, alpha = _obter_quadro_do_grupo(t)
        return alpha

    clip_video = VideoClip(make_frame=make_frame, duration=duracao_grupo)
    clip_mascara = VideoClip(make_frame=make_mask, duration=duracao_grupo, ismask=True)
    clip_video = clip_video.set_mask(clip_mascara)

    # Posição fixa (safe area, Fase 3, item 4): a base do bloco de legenda
    # sempre no mesmo lugar, longe da borda inferior — nunca cobre
    # elementos do Shorts nem "pula" de posição entre grupos.
    # `largura_maxima` já usa LEGEND_WIDTH_FRACTION < 1 - 2*SAFE_AREA_SIDE,
    # então fica centralizado dentro da margem lateral segura por
    # construção. O clamp em y_minimo é a defesa para o caso raro de um
    # grupo grande demais (3 linhas) empurrar o bloco para cima do que
    # SAFE_AREA_TOP permite.
    x_video = (largura_video - largura_maxima) // 2
    y_video = altura_video - int(altura_video * SAFE_AREA_BOTTOM) - altura_total
    y_minimo = int(altura_video * SAFE_AREA_TOP)
    y_video = max(y_minimo, y_video)
    clip_video = clip_video.set_start(inicio_grupo).set_position((x_video, y_video))

    return clip_video


def _criar_clips_de_legenda(grupos: List[List[PalavraLegenda]], largura_video: int, altura_video: int) -> List[VideoClip]:
    """Constrói o clip dinâmico de cada grupo e devolve a lista pronta para
    entrar na composição final. Só o PRIMEIRO grupo (`eh_hook=True`, Fase
    3, item 8) recebe a entrada de legenda mais pronunciada do hook."""
    return [
        _construir_clip_grupo(grupo, largura_video, altura_video, eh_hook=(indice == 0))
        for indice, grupo in enumerate(grupos)
    ]
