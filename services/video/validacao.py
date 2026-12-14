"""Módulo services.video.validacao (extraído de video_service)."""

import os
from typing import Optional, Sequence
from moviepy.editor import VideoFileClip
from services.video.constantes import LEGEND_FONT_SIZE, LEGEND_LINE_SPACING, LEGEND_WIDTH_FRACTION, SAFE_AREA_BOTTOM, SAFE_AREA_SIDE, SAFE_AREA_TOP, SHORT_DURACAO_MAXIMA


def _qa_audiovisual(
    caminho_video: str, largura: int, altura: int, timeline_broll: Optional[Sequence[dict]] = None
) -> bool:
    """QA via ffmpeg + safe area da legenda (pior caso: 2 linhas). Só erros reprovam."""
    from services import qa_audiovisual as qa

    erros, avisos = qa.avaliar_video(caminho_video, timeline_broll=timeline_broll)
    altura_linha = int(LEGEND_FONT_SIZE * 1.4)
    h = 2 * altura_linha + LEGEND_LINE_SPACING
    w = int(largura * LEGEND_WIDTH_FRACTION)
    y = max(int(altura * SAFE_AREA_TOP), altura - int(altura * SAFE_AREA_BOTTOM) - h)
    erros += qa.verificar_safe_area(
        largura, altura, (largura - w) // 2, y, w, h,
        {"topo": SAFE_AREA_TOP, "base": SAFE_AREA_BOTTOM, "lado": SAFE_AREA_SIDE},
    )
    for aviso in avisos:
        print(f"⚠️ QA: {aviso}")
    for erro in erros:
        print(f"❌ Falha no QA audiovisual: {erro}")
    return not erros


def validar_video_final(caminho_video: str, timeline_broll: Optional[Sequence[dict]] = None) -> bool:
    """Confirma os requisitos técnicos do arquivo de vídeo renderizado."""
    if not os.path.isfile(caminho_video):
        print(f"❌ Falha na validação: arquivo vazio ou inexistente em {caminho_video}")
        return False

    try:
        if os.path.getsize(caminho_video) <= 0:
            print(f"❌ Falha na validação: arquivo vazio ou inexistente em {caminho_video}")
            return False
    except OSError as err:
        print(f"❌ Falha na validação: não foi possível verificar o arquivo {caminho_video} ({err})")
        return False

    clip = None
    valido = False
    try:
        clip = VideoFileClip(caminho_video)
        largura, altura = clip.size
        if largura != 1080 or altura != 1920:
            print(f"❌ Falha na validação: dimensões incorretas {clip.size} (esperado 1080x1920)")
        elif clip.audio is None:
            print("❌ Falha na validação: o vídeo não possui faixa de áudio (clip.audio is None)")
        elif clip.duration is None or clip.duration <= 0:
            print(f"❌ Falha na validação: duração inválida {clip.duration} (esperado > 0)")
        elif clip.duration > SHORT_DURACAO_MAXIMA:
            print(f"❌ Falha na validação: duração {clip.duration:.1f}s excede o máximo de Short ({SHORT_DURACAO_MAXIMA:.0f}s)")
        else:
            valido = _qa_audiovisual(caminho_video, largura, altura, timeline_broll)
    except Exception as err:
        print(f"❌ Falha na validação: erro ao inspecionar o vídeo {caminho_video} ({err})")
    finally:
        if clip is not None:
            try:
                clip.close()
            except Exception as err:
                print(f"❌ Falha na validação: erro ao fechar o clip de vídeo ({err})")
                valido = False

    return valido
