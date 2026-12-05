"""Módulo services.video.efeitos (extraído de video_service)."""

import bisect
import math
import numpy as np
import random
from PIL import Image
from moviepy.editor import CompositeVideoClip, VideoClip, VideoFileClip
from services.media_service import ASPECT_RATIO
from typing import List, Optional
from services.video.constantes import BAR_BACKGROUND_COLOR, BAR_COLOR, BAR_HEIGHT, BAR_OPACITY, BLOCK_ZOOM_LEVELS, CROP_OFFSET_MAX_FRACTION, FADE_TIME, KEN_BURNS_ZOOM_MAX, PAN_MAX_FRACTION, VIDEO_HEIGHT, VIDEO_WIDTH, VIGNETTE_INTENSITY, ZOOM_TRANSICAO_DURACAO
from services.video.depuracao import _debug_registrar
from services.video.legendas import _ease_suave, _progresso_punch_hook


def _escolher_posicao_de_corte(sobra: float) -> float:
    """Escolhe um deslocamento de corte agradável em vez de sempre centralizar.

    Recebe o espaço "sobrando" (em pixels) para cortar de um lado e escolhe um
    ponto de corte levemente fora do centro, evitando que o resultado pareça
    sempre a mesma composição.
    """
    if sobra <= 0:
        return 0.0
    # Desloca até CROP_OFFSET_MAX_FRACTION da folga disponível para um dos
    # lados, nunca cortando de forma extrema. O sinal (esquerda/direita ou
    # cima/baixo) é aleatório.
    deslocamento_max = sobra * CROP_OFFSET_MAX_FRACTION
    return random.uniform(-deslocamento_max, deslocamento_max)


def normalize_frame_size(frame: np.ndarray, altura: int, largura: int) -> np.ndarray:
    """Garante que um array de frame OU máscara tenha EXATAMENTE
    `altura` x `largura` pixels, preservando o número de canais de entrada
    (funciona com grayscale `(H,W)`, máscara `(H,W,1)`, RGB `(H,W,3)` e
    RGBA `(H,W,4)`).

    Usada como blindagem central contra a classe de bug que causava
    `operands could not be broadcast together with shapes (1921,1080,3)
    (1918,1080,1)`: duas peças da composição (ex.: um segmento de B-roll e
    a máscara/overlay construída para o canvas "oficial") terminando com
    alturas ligeiramente diferentes por causa de arredondamentos
    independentes em crops/resizes anteriores.

    Estratégia deliberadamente conservadora — NUNCA distorce (nunca dá
    resize/stretch) e nunca faz broadcast artificial: quando o array é
    MAIOR que o alvo em algum eixo, corta o excedente centralizado; quando
    é MENOR, preenche a borda replicando o pixel mais próximo
    (`mode="edge"`, sem inventar cor nova nem preto artificial). Isso só é
    seguro porque a diferença esperada aqui é de arredondamento (poucos
    pixels) — nunca uma mudança real de proporção; um desvio grande
    (ex.: dezenas de pixels) é sinal de um bug diferente e mais sério, não
    algo para este utilitário "corrigir" silenciosamente.
    """
    if frame.ndim not in (2, 3):
        raise ValueError(
            f"normalize_frame_size: array com {frame.ndim} dimensões não é "
            f"suportado (esperado 2 = grayscale/máscara ou 3 = RGB/RGBA)."
        )

    h, w = frame.shape[:2]

    # --- eixo vertical (altura) ---
    if h > altura:
        sobra = h - altura
        y0 = sobra // 2
        frame = frame[y0 : y0 + altura]
    elif h < altura:
        falta = altura - h
        topo = falta // 2
        base = falta - topo
        pad_width = [(topo, base), (0, 0)] + [(0, 0)] * (frame.ndim - 2)
        frame = np.pad(frame, pad_width, mode="edge")

    # --- eixo horizontal (largura) ---
    h_atual, w_atual = frame.shape[:2]
    if w_atual > largura:
        sobra = w_atual - largura
        x0 = sobra // 2
        frame = frame[:, x0 : x0 + largura]
    elif w_atual < largura:
        falta = largura - w_atual
        esquerda = falta // 2
        direita = falta - esquerda
        pad_width = [(0, 0), (esquerda, direita)] + [(0, 0)] * (frame.ndim - 2)
        frame = np.pad(frame, pad_width, mode="edge")

    return frame


def _redimensionar_para_vertical(clip: VideoFileClip) -> VideoFileClip:
    """Corta o vídeo de fundo para o formato vertical 9:16 com crop inteligente.

    Em vez de sempre cortar exatamente no centro, escolhe um ponto de corte
    levemente deslocado quando há folga suficiente, resultando em uma
    composição um pouco mais agradável e menos repetitiva entre execuções.
    """
    w, h = clip.size

    if w / h > ASPECT_RATIO:
        nova_largura = h * ASPECT_RATIO
        sobra = w - nova_largura
        x1 = (w - nova_largura) / 2 + _escolher_posicao_de_corte(sobra)
        x1 = max(0, min(x1, w - nova_largura))
        clip = clip.crop(x1=x1, y1=0, width=nova_largura, height=h)
    else:
        nova_altura = w / ASPECT_RATIO
        sobra = h - nova_altura
        y1 = (h - nova_altura) / 2 + _escolher_posicao_de_corte(sobra)
        y1 = max(0, min(y1, h - nova_altura))
        clip = clip.crop(x1=0, y1=y1, width=w, height=nova_altura)

    _debug_registrar("02_crop", clip)

    clip = clip.resize(width=VIDEO_WIDTH)

    _debug_registrar("03_resize", clip)

    # Blindagem definitiva (Problema 4/5 da auditoria): `clip.resize(width=
    # VIDEO_WIDTH)` deixa a altura final a cargo do arredondamento interno
    # do MoviePy a partir da altura ORIGINAL deste vídeo específico — dois
    # vídeos de fundo diferentes (aspect ratios de origem diferentes) podem
    # terminar com alturas ligeiramente diferentes (1918 vs 1921px) mesmo
    # após o mesmo crop 9:16 + resize por largura. Forçamos aqui, de uma
    # vez por todas, TODO frame emitido por este clip a ter exatamente
    # VIDEO_WIDTH x VIDEO_HEIGHT — a MESMA função `normalize_frame_size`
    # usada nos testes de regressão do bug de broadcasting. Isso garante,
    # por construção, que TODOS os segmentos de B-roll concatenados em
    # `_montar_fundo_multiplo()` compartilham exatamente o mesmo tamanho de
    # canvas — a causa raiz do `operands could not be broadcast together`.
    if clip.size != (VIDEO_WIDTH, VIDEO_HEIGHT):
        clip = clip.fl_image(lambda frame: normalize_frame_size(frame, VIDEO_HEIGHT, VIDEO_WIDTH))
        clip.size = (VIDEO_WIDTH, VIDEO_HEIGHT)  # metadado (w, h) do MoviePy — fl_image não o recalcula sozinho

    _debug_registrar("03b_normalizado", clip)

    return clip


def _sequencia_zoom_por_bloco(quantidade_blocos: int) -> List[float]:
    """Gera uma sequência de níveis de zoom que nunca repete o valor anterior."""
    sequencia: List[float] = []
    anterior: Optional[float] = None

    for _ in range(quantidade_blocos):
        candidatos = [z for z in BLOCK_ZOOM_LEVELS if z != anterior]
        escolha = random.choice(candidatos)
        sequencia.append(escolha)
        anterior = escolha

    return sequencia


def _aplicar_ken_burns(
    clip: VideoFileClip,
    duracao_total: float,
    pontos_de_corte: List[float],
    eh_hook: bool = False,
) -> VideoClip:
    """Aplica um efeito Ken Burns sutil: zoom lento contínuo + zoom por segmento.

    `eh_hook=True` (Fase 3, item 8) soma um "punch" de zoom extra e rápido
    nos primeiros `HOOK_ZOOM_PUNCH_DURATION` segundos — ver
    `_progresso_punch_hook()`. Usado só no primeiro trecho de B-roll do
    vídeo; em todos os outros trechos o comportamento é idêntico ao de
    antes desta fase.

    IMPLEMENTAÇÃO AUTO-CONTIDA (reescrita após um bug de renderização): em
    vez de usar `.resize()` + `.set_position()` compostos dentro de um
    `CompositeVideoClip` — que acaba embrulhado em máscaras aninhadas pelo
    MoviePy e pode dessincronizar o tamanho da imagem com a posição
    calculada — este Ken Burns usa um único `make_frame` autossuficiente:
    a cada instante, recorta uma janela do frame ORIGINAL (nas dimensões
    reais do vídeo de fundo, já em 9:16) e amplia essa janela para
    EXATAMENTE o tamanho do canvas.

    Isso garante, por construção (não por "clamp" após o fato):
    - a janela de recorte NUNCA sai dos limites do frame original (as
      coordenadas de recorte são sempre calculadas dentro de [0, folga]);
    - o frame de saída tem SEMPRE exatamente `canvas_w x canvas_h`, porque
      é o próprio alvo do resize final — nunca "menor que o canvas";
    - não há bordas pretas possíveis, pois nunca existe um "canvas vazio"
      por trás — cada frame é 100% preenchido pelo recorte redimensionado.

    O zoom contínuo e o pan usam uma curva suave (`_ease_suave`) em vez de
    velocidade linear constante, e a troca de nível de zoom entre grupos de
    legenda é uma transição curta e suave (`ZOOM_TRANSICAO_DURACAO`) em vez
    de um degrau instantâneo — dá uma sensação de câmera "respirando" em
    vez de saltando, sem nenhum custo extra de renderização (é a mesma
    quantidade de operações por quadro, só com uma curva diferente).
    """
    canvas_w, canvas_h = clip.size

    limites = sorted(set([0.0, duracao_total] + [t for t in pontos_de_corte if 0 < t < duracao_total]))
    quantidade_segmentos = max(1, len(limites) - 1)
    sequencia_zoom = _sequencia_zoom_por_bloco(quantidade_segmentos)

    def indice_do_segmento(t: float) -> int:
        idx = bisect.bisect_right(limites, t) - 1
        return min(max(idx, 0), quantidade_segmentos - 1)

    direcao_x = random.choice([-1, 1])
    direcao_y = random.choice([-1, 1])

    def fator_zoom(t: float) -> float:
        """Fator de zoom (sempre >= 1.0): zoom lento contínuo + zoom por
        segmento, somados de forma aditiva para ficar sempre sutil."""
        idx = indice_do_segmento(t)
        zoom_alvo = sequencia_zoom[idx]

        # Suaviza a troca de nível de zoom: nos primeiros
        # ZOOM_TRANSICAO_DURACAO segundos de um novo segmento, interpola do
        # nível anterior até o novo em vez de saltar instantaneamente.
        if idx > 0:
            tempo_no_segmento = t - limites[idx]
            if tempo_no_segmento < ZOOM_TRANSICAO_DURACAO:
                zoom_anterior = sequencia_zoom[idx - 1]
                progresso_transicao = _ease_suave(tempo_no_segmento / ZOOM_TRANSICAO_DURACAO)
                zoom_bloco = zoom_anterior + (zoom_alvo - zoom_anterior) * progresso_transicao
            else:
                zoom_bloco = zoom_alvo
        else:
            zoom_bloco = zoom_alvo

        progresso_geral = _ease_suave(min(t / duracao_total, 1.0)) if duracao_total > 0 else 0.0
        zoom_lento = 1.0 + (KEN_BURNS_ZOOM_MAX - 1.0) * progresso_geral
        punch_hook = _progresso_punch_hook(t, eh_hook)
        return max(1.0, 1.0 + (zoom_bloco - 1.0) + (zoom_lento - 1.0) + punch_hook)

    def make_frame(t: float) -> np.ndarray:
        frame_original = clip.get_frame(t)
        altura_original, largura_original = frame_original.shape[:2]
        fator = fator_zoom(t)

        # Janela de recorte, em pixels do frame ORIGINAL. Como fator >= 1,
        # a janela é sempre <= ao frame original (nunca precisa "inventar"
        # pixels fora dele).
        crop_w = min(largura_original, max(1, int(round(largura_original / fator))))
        crop_h = min(altura_original, max(1, int(round(altura_original / fator))))

        folga_x = largura_original - crop_w  # quanto a janela pode "andar" na horizontal
        folga_y = altura_original - crop_h   # quanto pode "andar" na vertical

        progresso_pan_linear = min(t / duracao_total, 1.0) if duracao_total > 0 else 0.0
        progresso_pan = (_ease_suave(progresso_pan_linear) - 0.5) * 2

        # Deslocamento desejado (na escala do canvas final, para manter a
        # mesma sensação de movimento configurada em PAN_MAX_FRACTION),
        # convertido para o espaço do frame original e travado dentro da
        # folga REAL disponível — nunca pode ultrapassar os limites do
        # frame original, então nunca revela "vazio".
        desloc_x_desejado = (direcao_x * PAN_MAX_FRACTION * canvas_w * progresso_pan) / fator
        desloc_y_desejado = (direcao_y * PAN_MAX_FRACTION * canvas_h * progresso_pan) / fator
        limite_x = folga_x / 2
        limite_y = folga_y / 2
        desloc_x = max(-limite_x, min(limite_x, desloc_x_desejado))
        desloc_y = max(-limite_y, min(limite_y, desloc_y_desejado))

        x0 = int(round(folga_x / 2 + desloc_x))
        y0 = int(round(folga_y / 2 + desloc_y))
        x0 = max(0, min(x0, folga_x))
        y0 = max(0, min(y0, folga_y))

        recorte = frame_original[y0:y0 + crop_h, x0:x0 + crop_w]

        if recorte.shape[1] == canvas_w and recorte.shape[0] == canvas_h:
            return recorte

        imagem_final = Image.fromarray(recorte).resize((canvas_w, canvas_h), Image.BILINEAR)
        return np.array(imagem_final)

    clip_ken_burns = VideoClip(make_frame=make_frame, duration=duracao_total)
    clip_ken_burns.fps = getattr(clip, "fps", None) or 24
    return clip_ken_burns


def _aplicar_vinheta(clip: CompositeVideoClip, intensidade: float = VIGNETTE_INTENSITY) -> CompositeVideoClip:
    """Aplica uma vinheta discreta (escurecimento sutil nos cantos)."""
    if intensidade <= 0:
        return clip

    largura, altura = clip.size
    y, x = np.ogrid[:altura, :largura]
    centro_x, centro_y = largura / 2, altura / 2
    distancia_max = math.hypot(centro_x, centro_y)

    distancia_normalizada = np.hypot(x - centro_x, y - centro_y) / distancia_max
    mascara = 1.0 - intensidade * (distancia_normalizada ** 2)
    mascara = np.clip(mascara, 1.0 - intensidade, 1.0)
    mascara = mascara[..., np.newaxis]  # broadcast para os 3 canais RGB

    def aplicar_mascara(frame: np.ndarray) -> np.ndarray:
        return np.clip(frame.astype(np.float32) * mascara, 0, 255).astype("uint8")

    return clip.fl_image(aplicar_mascara)


def _aplicar_fade_video_suave(clip: CompositeVideoClip, duracao_fade: float) -> CompositeVideoClip:
    """Fade de abertura/fechamento com curva suave (`_ease_suave`) em vez da
    rampa linear padrão do MoviePy (`vfx.fadein`/`vfx.fadeout`).

    Mesmo custo por quadro do fade padrão (uma multiplicação do frame por
    um escalar) — só muda a curva do escalar, então não há impacto
    perceptível no tempo de renderização. Feito num único `fl()` para
    entrada e saída juntas, em vez de dois `.fx()` encadeados.
    """
    duracao_total = clip.duration

    def fator_fade(t: float) -> float:
        if t < duracao_fade:
            return _ease_suave(t / duracao_fade)
        tempo_restante = duracao_total - t
        if tempo_restante < duracao_fade:
            return _ease_suave(tempo_restante / duracao_fade)
        return 1.0

    def transformar(get_frame, t):
        frame = get_frame(t)
        fator = fator_fade(t)
        if fator >= 1.0:
            return frame
        return (frame.astype(np.float32) * fator).astype("uint8")

    return clip.fl(transformar, keep_duration=True)


def _criar_barra_progresso(largura: int, duracao: float) -> VideoClip:
    """Cria uma barra de progresso fina e elegante no topo do vídeo.

    A barra só começa a avançar depois que o fade de abertura termina, e
    chega aos 100% exatamente quando o fade de fechamento começa — assim
    "progresso completo" e "tela escurecendo" acontecem como um único
    gesto, em vez de dois eventos quase simultâneos mas descoordenados.
    Reaproveita FADE_TIME, que já é conhecido nesse ponto — nenhum cálculo
    novo caro, só desloca a janela em que o avanço acontece.
    """
    inicio_avanco = FADE_TIME
    fim_avanco = max(inicio_avanco + 0.01, duracao - FADE_TIME)
    duracao_avanco = fim_avanco - inicio_avanco

    def make_frame(t: float) -> np.ndarray:
        frame = np.empty((BAR_HEIGHT, largura, 3), dtype=np.uint8)
        frame[:, :] = BAR_BACKGROUND_COLOR

        if t <= inicio_avanco:
            progresso_exato = 0.0
        elif t >= fim_avanco:
            progresso_exato = float(largura)
        else:
            progresso_exato = largura * (t - inicio_avanco) / duracao_avanco

        progresso_px = int(progresso_exato)
        fracao = progresso_exato - progresso_px  # parte sub-pixel da borda de avanço

        if progresso_px > 0:
            frame[:, :progresso_px] = BAR_COLOR

        # Mistura o pixel exatamente na borda proporcionalmente à fração —
        # sem isso, a borda "pula" um pixel inteiro por vez (visível como um
        # leve serrilhado/tremor após a compressão do vídeo). Custo: um
        # único pixel de largura calculado por quadro, desprezível.
        if fracao > 0 and progresso_px < largura:
            frame[:, progresso_px] = [
                int(bg * (1 - fracao) + fg * fracao)
                for bg, fg in zip(BAR_BACKGROUND_COLOR, BAR_COLOR)
            ]

        return frame

    barra = VideoClip(make_frame=make_frame, duration=duracao)
    barra = barra.set_position((0, 0)).set_opacity(BAR_OPACITY)
    return barra
