"""Módulo services.video.transcricao (extraído de video_service)."""

import numpy as np
import os
import re
import subprocess
import time
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from math import ceil
from faster_whisper import WhisperModel
from typing import List, Optional, Tuple
from services.video.constantes import DURACAO_MINIMA_SEGURANCA, MAX_GROUP_WORDS, MIN_GROUP_WORDS, PAUSA_MINIMA_QUEBRA, TRANSCRIPTION_ENGINE, WHISPER_COMPUTE_TYPE, WHISPER_LANGUAGE, WHISPER_MODEL_SIZE


# Palavras (e categorias) consideradas "importantes" pelo detector de
# palavras-chave (etapa 8). O detector APENAS marca `is_keyword=True` — ele
# não aplica nenhum efeito visual; isso fica reservado para uma fase futura.
PALAVRAS_CHAVE = {
    "nasa", "lua", "marte", "sol", "terra", "universo",
    "buraco", "negro", "dna", "oceano",
    "bilhoes", "bilhao", "milhoes", "milhao",
    "gigante", "minusculo", "maior", "menor",
    "primeiro", "primeira", "ultimo", "ultima",
    "recorde", "ano", "anos",
}


@dataclass
class PalavraLegenda:
    """Estrutura interna de cada palavra transcrita, usada em toda a
    renderização das legendas (agrupamento, cache, animação)."""
    palavra: str
    start: float
    end: float
    duration: float
    index: int
    is_keyword: bool = False
    future_effect: Optional[str] = None  # reservado para uso futuro; não usado ainda


def _normalizar_palavra(palavra: str) -> str:
    """Remove acentos e pontuação, deixando minúsculo — usado só para
    comparações internas (palavra-chave, palavras inseparáveis)."""
    sem_acento = unicodedata.normalize("NFKD", palavra).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]", "", sem_acento.lower())


def _mapear_cenas_a_trechos(cenas: List[dict], palavras: List["PalavraLegenda"]) -> List[dict]:
    """Alinha cenas monotonicamente ao Whisper; usa proporção de caracteres se fraco."""
    if not cenas or not palavras:
        return []

    tokens_whisper = [_normalizar_palavra(p.palavra) for p in palavras]
    pesos = [max(1, len(str(cena.get("narracao", "")).strip())) for cena in cenas]
    peso_total = sum(pesos)
    inicio_total = palavras[0].start
    fim_total = palavras[-1].end
    limites_whisper = sorted({
        instante
        for palavra in palavras
        for instante in (palavra.start, palavra.end)
    })

    def limite_proporcional(fracao: float) -> float:
        alvo = inicio_total + max(0.0, min(1.0, fracao)) * (fim_total - inicio_total)
        return min(limites_whisper, key=lambda instante: abs(instante - alvo))

    resultado = []
    cursor_whisper = 0
    cursor_peso = 0
    fim_anterior = inicio_total
    for cena, peso in zip(cenas, pesos):
        tokens_cena = [
            _normalizar_palavra(token)
            for token in re.findall(r"[A-Za-zÀ-ÿ0-9]+", str(cena.get("narracao", "")))
        ]
        tokens_cena = [token for token in tokens_cena if token]
        blocos = SequenceMatcher(
            None,
            tokens_cena,
            tokens_whisper[cursor_whisper:],
            autojunk=False,
        ).get_matching_blocks()
        correspondencias = [bloco for bloco in blocos if bloco.size]
        total_correspondencias = sum(bloco.size for bloco in correspondencias)
        minimo_correspondencias = max(2, ceil(len(tokens_cena) * 0.55))

        if tokens_cena and total_correspondencias >= minimo_correspondencias:
            primeiro = cursor_whisper + correspondencias[0].b
            ultimo_bloco = correspondencias[-1]
            ultimo = cursor_whisper + ultimo_bloco.b + ultimo_bloco.size - 1
            inicio, fim = palavras[primeiro].start, palavras[ultimo].end
            metodo = "whisper_match"
            cursor_whisper = ultimo + 1
        else:
            cursor_peso_seguinte = cursor_peso + peso
            inicio = limite_proporcional(cursor_peso / peso_total)
            fim = limite_proporcional(cursor_peso_seguinte / peso_total)
            metodo = "proporcional"

        inicio = max(inicio, fim_anterior)
        fim = max(fim, inicio)
        resultado.append({
            "inicio_s": inicio,
            "fim_s": fim,
            "consultas_visuais_en": list(cena.get("consultas_visuais_en") or []),
            "metodo": metodo,
        })
        fim_anterior = fim
        cursor_peso += peso

    return resultado


_REGEX_NUMERO = re.compile(r"^\d+([.,]\d+)?%?$")


_REGEX_ANO = re.compile(r"^(1[6-9]|20)\d{2}$")


def _eh_palavra_chave(palavra: str) -> bool:
    """Detector de palavras importantes (etapa 8): apenas marca, não aplica
    nenhum efeito visual — isso fica para uma fase futura."""
    normalizada = _normalizar_palavra(palavra)
    if normalizada in PALAVRAS_CHAVE:
        return True

    apenas_numero = re.sub(r"[^\d.,%]", "", palavra)
    if apenas_numero and (_REGEX_NUMERO.match(apenas_numero) or _REGEX_ANO.match(apenas_numero)):
        return True

    return False


def transcrever_narracao(caminho_audio: str) -> List[PalavraLegenda]:
    """Transcreve a narração com faster-whisper e devolve timestamps por
    palavra. Roda sobre a narração original (limpa), antes da mixagem com
    música, para não prejudicar a precisão da transcrição.
    """
    print(f"📝 Iniciando transcrição ({TRANSCRIPTION_ENGINE}, modelo '{WHISPER_MODEL_SIZE}')...")
    inicio = time.perf_counter()

    try:
        audio_decodificado = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-i",
                os.path.abspath(caminho_audio),
                "-f",
                "f32le",
                "-acodec",
                "pcm_f32le",
                "-ac",
                "1",
                "-ar",
                "16000",
                "pipe:1",
            ],
            check=True,
            capture_output=True,
        )
        audio = np.frombuffer(audio_decodificado.stdout, dtype=np.float32)
        if audio.size == 0:
            raise ValueError("O FFmpeg não retornou amostras de áudio.")

        modelo = WhisperModel(WHISPER_MODEL_SIZE, device="cpu", compute_type=WHISPER_COMPUTE_TYPE)
        segmentos, _info = modelo.transcribe(
            audio,
            language=WHISPER_LANGUAGE,
            word_timestamps=True,
            vad_filter=True,
        )
    except Exception as err:
        # Cobre tanto falha ao carregar/baixar os pesos do modelo quanto
        # falha ao decodificar um áudio inválido.
        raise RuntimeError(f"❌ Whisper: falha na transcrição ({err}).") from err

    palavras: List[PalavraLegenda] = []
    try:
        for segmento in segmentos:
            for palavra_w in (segmento.words or []):
                texto = palavra_w.word.strip()
                if not texto:
                    continue

                inicio_p, fim_p = float(palavra_w.start), float(palavra_w.end)
                if fim_p <= inicio_p:
                    fim_p = inicio_p + DURACAO_MINIMA_SEGURANCA  # segurança contra timestamps degenerados

                palavras.append(PalavraLegenda(
                    palavra=texto,
                    start=inicio_p,
                    end=fim_p,
                    duration=fim_p - inicio_p,
                    index=len(palavras),
                    is_keyword=_eh_palavra_chave(texto),
                ))
    except Exception as err:
        raise RuntimeError(f"❌ Whisper: falha ao processar os segmentos transcritos ({err}).") from err

    if not palavras:
        raise ValueError("A transcrição não retornou nenhuma palavra — verifique o áudio gerado.")

    print(f"🎤 Transcrição concluída em {time.perf_counter() - inicio:.2f}s")
    print(f"📚 {len(palavras)} palavras")
    return palavras


FINAIS_DE_FRASE = {".", "!", "?", "…"}


def _limitar_palavras_a_duracao(
    palavras: List[PalavraLegenda], duracao_maxima: float
) -> Tuple[List[PalavraLegenda], int]:
    """Garante que nenhuma palavra transcrita ultrapasse a duração real do
    áudio/vídeo final.

    Timestamps além da duração real acontecem de verdade com o Whisper —
    silêncio residual, comportamento do VAD, ou uma pequena diferença entre
    a duração decodificada do áudio e sua duração real. Sem esse limite, as
    legendas geradas a partir desses timestamps fazem a composição final
    "esticar" além do fundo (Ken Burns), e o `CompositeVideoClip` passa a
    exibir preto sólido (seu `bg_color` padrão) nos instantes em que o
    fundo já não está mais "tocando" — a causa raiz confirmada de uma faixa
    quase totalmente preta perto do fim do vídeo.

    Esta é a correção na fonte: valida os dados assim que chegam da
    transcrição, então tudo que é derivado deles (agrupamento, legendas,
    pontos de corte do Ken Burns) já nasce consistente — não precisa de
    nenhum ajuste ou "offset" espalhado por outras funções.

    Retorna a lista corrigida e a quantidade de palavras que precisaram de
    algum ajuste (descartadas ou só com o timestamp encurtado) — usado só
    para o log, não afeta o comportamento.
    """
    limite_inicio = max(0.0, duracao_maxima - DURACAO_MINIMA_SEGURANCA)
    resultado: List[PalavraLegenda] = []
    quantidade_ajustada = 0

    for palavra in palavras:
        novo_start = min(palavra.start, limite_inicio)
        novo_end = min(palavra.end, duracao_maxima)
        if novo_end <= novo_start:
            quantidade_ajustada += 1
            continue  # a palavra ficaria com duração zero/negativa após o corte; descarta

        if novo_start != palavra.start or novo_end != palavra.end:
            quantidade_ajustada += 1
        palavra.start = novo_start
        palavra.end = novo_end
        palavra.duration = novo_end - novo_start
        resultado.append(palavra)

    return resultado, quantidade_ajustada


def agrupar_palavras_em_blocos(palavras: List[PalavraLegenda]) -> List[List[PalavraLegenda]]:
    """Agrupa as palavras em blocos de MIN_GROUP_WORDS a MAX_GROUP_WORDS,
    fechando o grupo preferencialmente em fim de frase ou pausa natural —
    nunca no meio de uma ideia, quando é possível evitar.
    """
    grupos: List[List[PalavraLegenda]] = []
    atual: List[PalavraLegenda] = []

    for i, palavra in enumerate(palavras):
        atual.append(palavra)

        ultima_letra = palavra.palavra.rstrip()[-1:]
        fim_de_frase = ultima_letra in FINAIS_DE_FRASE
        proxima = palavras[i + 1] if i + 1 < len(palavras) else None
        pausa = (proxima.start - palavra.end) if proxima else None
        pausa_longa = pausa is not None and pausa >= PAUSA_MINIMA_QUEBRA

        atingiu_maximo = len(atual) >= MAX_GROUP_WORDS
        pode_fechar = len(atual) >= MIN_GROUP_WORDS
        eh_ultima_palavra = proxima is None

        deve_fechar = atingiu_maximo or eh_ultima_palavra or (pode_fechar and (fim_de_frase or pausa_longa))

        if deve_fechar:
            grupos.append(atual)
            atual = []

    if atual:
        # Sobra de palavras menor que o mínimo (fim do roteiro): funde no
        # grupo anterior se couber, em vez de deixar um grupo órfão.
        if grupos and len(grupos[-1]) + len(atual) <= MAX_GROUP_WORDS:
            grupos[-1].extend(atual)
        else:
            grupos.append(atual)

    print(f"🎬 {len(grupos)} grupos")
    return grupos


def _reagrupar_ate_teto(
    segmentos: List[Tuple[float, float]], teto: int
) -> List[Tuple[float, float]]:
    """Funde segmentos adjacentes (sempre preservando os limites originais
    — nunca corta no meio de um grupo de legenda) até que a quantidade
    total não ultrapasse `teto`. A cada rodada, funde o par adjacente de
    MENOR duração somada, para manter o ritmo de corte o mais equilibrado
    possível em vez de sempre fundir do mesmo lado."""
    segmentos = list(segmentos)
    while len(segmentos) > teto and len(segmentos) > 1:
        menor_indice, menor_soma = 0, float("inf")
        for indice in range(len(segmentos) - 1):
            soma = (segmentos[indice][1] - segmentos[indice][0]) + (
                segmentos[indice + 1][1] - segmentos[indice + 1][0]
            )
            if soma < menor_soma:
                menor_indice, menor_soma = indice, soma
        inicio = segmentos[menor_indice][0]
        fim = segmentos[menor_indice + 1][1]
        segmentos[menor_indice : menor_indice + 2] = [(inicio, fim)]
    return segmentos


def _texto_do_segmento(segmento: Tuple[float, float], palavras: List["PalavraLegenda"]) -> str:
    """Reconstrói o texto REALMENTE narrado dentro de um trecho de B-roll
    `(inicio, fim)`, a partir das mesmas `PalavraLegenda` (com timestamp
    por palavra) já produzidas por `transcrever_narracao()` — a estrutura
    de segmentação que o projeto já possui (Fase 2, item 2: não duplica o
    roteiro inteiro nem cria um segundo mecanismo de divisão).

    Usa o INÍCIO da palavra (`palavra.start`) para decidir a que trecho
    ela pertence — mesmo critério já usado por `_definir_segmentos_broll()`
    para os pontos de corte, então uma palavra nunca "pertence" a um
    trecho diferente do que aparece visualmente na tela naquele
    instante."""
    inicio, fim = segmento
    palavras_do_trecho = [p.palavra for p in palavras if inicio <= p.start < fim]
    return " ".join(palavras_do_trecho).strip()
