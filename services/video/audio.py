"""Módulo services.video.audio (extraído de video_service)."""

import math
import moviepy.audio.fx.all as afx
import numpy as np
import os
import subprocess
import tempfile
from moviepy.editor import AudioFileClip, CompositeAudioClip
from typing import Optional
from services.video.constantes import AUDIO_LOUDNESS_RANGE_LU, AUDIO_LOUDNESS_TARGET_LUFS, AUDIO_LOUDNESS_TRUE_PEAK_DBTP, ENABLE_SOFT_LIMITER, MUSIC_FADE_IN, MUSIC_FADE_OUT, MUSIC_LOOP, MUSIC_VOLUME, MUSIC_VOLUME_FALLBACK_FRACTION, VOICE_COMPRESSION_DRIVE, VOICE_VOLUME


def normalizar_loudness_arquivo(caminho: str) -> None:
    """Aplica loudnorm ao áudio do arquivo final, preservando o vídeo sem reencode."""
    pasta = os.path.dirname(os.path.abspath(caminho))
    fd, temporario = tempfile.mkstemp(prefix=".loudnorm-", suffix=".mp4", dir=pasta)
    os.close(fd)
    filtro = (
        f"loudnorm=I={AUDIO_LOUDNESS_TARGET_LUFS}:"
        f"TP={AUDIO_LOUDNESS_TRUE_PEAK_DBTP}:LRA={AUDIO_LOUDNESS_RANGE_LU}"
    )
    try:
        resultado = subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error", "-i", caminho,
                "-map", "0:v:0", "-map", "0:a:0", "-map_metadata", "0",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-af", filtro, "-movflags", "+faststart", temporario,
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=600,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        if resultado.returncode != 0:
            detalhe = resultado.stderr.strip()[:500]
            raise RuntimeError(f"Falha ao normalizar loudness do vídeo final: {detalhe}")
        os.replace(temporario, caminho)
    finally:
        if os.path.exists(temporario):
            os.remove(temporario)


# ---------------------------------------------------------------------------
# 3.3 MIXAGEM DE ÁUDIO (narração + música de fundo)
# ---------------------------------------------------------------------------
def _carregar_musica_de_fundo(caminho: str, duracao_alvo: float) -> Optional[AudioFileClip]:
    """Carrega a música de fundo e a ajusta à duração da narração.

    Retorna `None` (com um aviso) caso o arquivo não exista ou não possa ser
    carregado, para que o vídeo continue sendo gerado normalmente sem música.
    """
    if not os.path.exists(caminho):
        print(f"⚠️ Música de fundo '{caminho}' não encontrada. Gerando vídeo sem música.")
        return None

    try:
        musica = AudioFileClip(caminho)
    except Exception as err:
        print(f"⚠️ Não foi possível carregar a música '{caminho}' ({err}). Gerando vídeo sem música.")
        return None

    # Normaliza a música (baseado no trecho completo do arquivo) ANTES de
    # cortar/repetir, para que o ganho reflita a dinâmica real da faixa.
    # Isso faz com que músicas diferentes, com masterizações diferentes,
    # produzam um resultado final consistente ao aplicar o mesmo MUSIC_VOLUME.
    try:
        try:
            musica = afx.audio_normalize(musica)
        except Exception as err:
            # Ex.: arquivo silencioso (max_volume=0) causaria divisão por zero.
            print(f"⚠️ Não foi possível normalizar a música ({err}); usando volume original.")

        # Ajusta a duração: repete em loop se for mais curta, corta se for maior.
        if musica.duration < duracao_alvo:
            if MUSIC_LOOP:
                musica = afx.audio_loop(musica, duration=duracao_alvo)
            # Se MUSIC_LOOP for False, a música simplesmente termina antes do
            # fim do vídeo e o restante fica em silêncio — comportamento aceito
            # deliberadamente, nada a processar aqui.
        else:
            musica = musica.subclip(0, duracao_alvo)

        musica = afx.audio_fadein(musica, MUSIC_FADE_IN)
        musica = afx.audio_fadeout(musica, MUSIC_FADE_OUT)
        musica = afx.volumex(musica, MUSIC_VOLUME)
    except Exception:
        try:
            musica.close()
        except Exception as err:
            print(f"⚠️ Não foi possível fechar a música após uma falha ({err}).")
        raise

    print("🎵 Música carregada")
    return musica


def _processar_narracao(clip_narracao: AudioFileClip) -> AudioFileClip:
    """Normaliza o volume da narração e, opcionalmente, aplica um limitador leve.

    A normalização (`audio_normalize`, nativo do MoviePy) é sempre aplicada e
    evita diferenças perceptíveis de volume entre vídeos quando a narração
    vem um pouco mais baixa — isso sozinho já resolve o principal problema
    de consistência entre execuções.

    A saturação suave em "S" (tanh) é um recurso OPCIONAL, controlado por
    `ENABLE_SOFT_LIMITER` (desligado por padrão). Ela funciona mais como um
    saturador/limitador leve do que um compressor de verdade (não tem
    threshold/ratio/attack/release), e pode introduzir uma distorção
    harmônica sutil em picos que já estão no teto após a normalização — por
    isso fica desligada por padrão. Quando `ENABLE_SOFT_LIMITER=False`,
    nenhum processamento adicional além da normalização e do ganho ocorre.
    """
    narracao = afx.audio_normalize(clip_narracao)

    if ENABLE_SOFT_LIMITER:
        drive = VOICE_COMPRESSION_DRIVE
        limite = math.tanh(drive)  # normaliza a saída de volta para a escala original

        def saturar(get_frame, t):
            amostras = get_frame(t)
            return np.tanh(amostras * drive) / limite

        narracao = narracao.fl(saturar)

    narracao = afx.volumex(narracao, VOICE_VOLUME)
    return narracao


def add_sound_effect(clip_audio: AudioFileClip, caminho_efeito: Optional[str] = None) -> AudioFileClip:
    """Reservado para uso futuro: adicionar efeitos sonoros pontuais.

    Por enquanto não faz nada além de devolver o áudio original — nenhum
    efeito sonoro é utilizado nesta etapa do projeto. Mantida aqui apenas
    como ponto de extensão para quando efeitos sonoros forem implementados.
    """
    return clip_audio


def montar_audio_final(
    clip_narracao: AudioFileClip,
    clip_musica: Optional[AudioFileClip] = None,
) -> CompositeAudioClip:
    """Monta o áudio final do vídeo, misturando narração e música de fundo.

    A narração é sempre normalizada (e, opcionalmente, levemente saturada) e
    mantida como a camada mais alta da mixagem. A música (quando existir)
    entra por baixo, em volume discreto, garantindo que a narração nunca
    perca a clareza.
    """
    print("🎙 Narração carregada")
    narracao = _processar_narracao(clip_narracao)
    narracao = add_sound_effect(narracao)  # sem efeito por enquanto

    volume_musica = MUSIC_VOLUME
    if clip_musica is not None and volume_musica >= VOICE_VOLUME:
        # Segurança extra: a narração deve sempre ficar mais alta que a
        # música, mesmo que alguém ajuste as constantes de forma incorreta.
        print("⚠️ MUSIC_VOLUME estava igual ou maior que VOICE_VOLUME; reduzindo automaticamente.")
        volume_musica = VOICE_VOLUME * MUSIC_VOLUME_FALLBACK_FRACTION
        clip_musica = afx.volumex(clip_musica, volume_musica / MUSIC_VOLUME)

    camadas = [narracao] if clip_musica is None else [clip_musica, narracao]
    audio_final = CompositeAudioClip(camadas).set_duration(narracao.duration)

    # CompositeAudioClip não define `.fps` sozinho (é uma lacuna conhecida
    # do MoviePy). Sem isso, qualquer código futuro que dependa de sample
    # rate (ex.: Whisper, corte por amostra) quebraria com AttributeError.
    audio_final.fps = getattr(clip_narracao, "fps", None) or 44100

    print("🎚 Mixagem concluída")
    return audio_final
