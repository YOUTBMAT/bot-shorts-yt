"""Módulo services.video.depuracao (extraído de video_service)."""

import numpy as np
import os
from PIL import Image
from moviepy.editor import CompositeVideoClip
from typing import Optional
from services.video.constantes import DEBUG_RENDER, DEBUG_RENDER_DIR, DEBUG_RENDER_INSTANTE_FRACAO


def _debug_registrar(etapa: str, clip, instante: Optional[float] = None) -> None:
    """Registra o estado de um clip da pipeline no modo de diagnóstico.

    Só faz alguma coisa quando `DEBUG_RENDER=True` (o custo, desligado, é um
    único `if` por chamada). Quando ligado, imprime tipo do clip, tamanho,
    duração, fps e posição, lista os subclipes se for um
    `CompositeVideoClip`, e salva um frame PNG no mesmo instante relativo
    (por padrão, 50% da duração) em `DEBUG_RENDER_DIR/<etapa>.png` — assim
    dá pra abrir os PNGs de todas as etapas lado a lado e ver exatamente em
    qual delas o frame deixa de preencher o canvas.
    """
    if not DEBUG_RENDER:
        return

    os.makedirs(DEBUG_RENDER_DIR, exist_ok=True)

    tipo = type(clip).__name__
    largura, altura = clip.size if getattr(clip, "size", None) else (None, None)
    duracao = getattr(clip, "duration", None)
    fps = getattr(clip, "fps", None)

    if instante is None:
        instante = (duracao * DEBUG_RENDER_INSTANTE_FRACAO) if duracao else 0.0
    if duracao:
        instante = max(0.0, min(instante, duracao - 0.001))
    else:
        instante = 0.0

    pos_str = "n/d"
    pos_fn = getattr(clip, "pos", None)
    if pos_fn is not None:
        try:
            pos_str = str(pos_fn(instante))
        except Exception as err:
            pos_str = f"erro ao ler pos(): {err}"

    print(f"🔍 [DEBUG_RENDER] {etapa}")
    print(f"    tipo={tipo}  tamanho={largura}x{altura}  duracao={duracao}  fps={fps}")
    print(f"    posicao em t={instante:.2f}s: {pos_str}")

    if isinstance(clip, CompositeVideoClip):
        print(f"    subclipes ({len(clip.clips)}):")
        for i, sub in enumerate(clip.clips):
            sub_tamanho = getattr(sub, "size", None)
            sub_start = getattr(sub, "start", None)
            print(f"      [{i}] tipo={type(sub).__name__} tamanho={sub_tamanho} start={sub_start}")

    try:
        frame = clip.get_frame(instante)
        altura_real, largura_real = frame.shape[0], frame.shape[1]
        bate = (largura_real, altura_real) == (largura, altura)
        print(
            f"    frame real em t={instante:.2f}s: shape={frame.shape}  "
            f"bate com o tamanho declarado ({largura}x{altura})? {bate}"
        )

        caminho_png = os.path.join(DEBUG_RENDER_DIR, f"{etapa}.png")
        Image.fromarray(frame).save(caminho_png)
        print(f"    frame salvo em: {caminho_png}")
    except Exception as err:
        print(f"    ⚠️ não foi possível capturar/salvar o frame desta etapa: {err}")

    print()


def _debug_inspecionar_clip(indice, clip, instante: float = 0.0) -> None:
    """Imprime os atributos detalhados de UM clip: tipo, size, mask, start,
    end, position, relative_pos, ismask. Usado para vasculhar clip a clip
    dentro de uma composição, procurando qualquer um que destoe dos demais
    (tamanho diferente, posição deslocada, etc.)."""
    tipo = type(clip).__name__
    tamanho = getattr(clip, "size", None)
    tem_mask = getattr(clip, "mask", None) is not None
    start = getattr(clip, "start", None)
    end = getattr(clip, "end", None)
    duracao = getattr(clip, "duration", None)
    ismask = getattr(clip, "ismask", None)
    relative_pos = getattr(clip, "relative_pos", None)

    pos_valor = "n/d"
    pos_fn = getattr(clip, "pos", None)
    if pos_fn is not None:
        try:
            pos_valor = pos_fn(instante)
        except Exception as err:
            pos_valor = f"erro: {err}"

    print(
        f"  [{indice}] tipo={tipo} size={tamanho} mask={tem_mask} ismask={ismask} "
        f"start={start} end={end} duracao={duracao} pos={pos_valor} relative_pos={relative_pos}"
    )


def _debug_registrar_composicao(etapa: str, video_final: CompositeVideoClip, instante: Optional[float] = None) -> None:
    """Versão detalhada de `_debug_registrar`, específica para o
    CompositeVideoClip final: além do resumo padrão, inspeciona TODOS os
    subclipes com `_debug_inspecionar_clip` e imprime o `bg_color` e o
    `transparent` do composite — que é quem decide se sobra 'fundo preto'
    aparecendo atrás de algum clip."""
    if not DEBUG_RENDER:
        return

    _debug_registrar(etapa, video_final, instante)

    if instante is None:
        instante = (video_final.duration * DEBUG_RENDER_INSTANTE_FRACAO) if video_final.duration else 0.0

    print(f"🔍 [DEBUG_RENDER] {etapa} — inspeção clip a clip:")
    print(f"    CompositeVideoClip.size (o que define o canvas final) = {video_final.size}")
    print(f"    bg_color = {getattr(video_final, 'bg_color', 'n/d')}")
    for i, sub in enumerate(video_final.clips):
        _debug_inspecionar_clip(i, sub, instante)
    print()


def _debug_aplicar_borda_canvas(clip, espessura: int = 4, cor=(255, 0, 0)):
    """Desenha uma borda diretamente NOS PIXELS do frame final, exatamente
    nas bordas do canvas do clip — não é um overlay separado, é o próprio
    array de pixels do frame que recebe a borda. Usado só em investigação
    (DEBUG_RENDER=True) para visualizar onde o MoviePy acredita que o vídeo
    termina, mesmo que o conteúdo real não preencha até lá."""

    def aplicar(frame: np.ndarray) -> np.ndarray:
        frame = frame.copy()
        e = min(espessura, frame.shape[0] // 2, frame.shape[1] // 2)
        frame[:e, :] = cor
        frame[-e:, :] = cor
        frame[:, :e] = cor
        frame[:, -e:] = cor
        return frame

    return clip.fl_image(aplicar)
