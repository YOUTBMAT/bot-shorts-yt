"""Módulo services.video.constantes (extraído de video_service)."""

from services.media_service import ASPECT_RATIO
from typing import List, Tuple


# --- Vídeo (MoviePy) ---
VIDEO_SAIDA_PATH: str = "video_final.mp4"
VIDEO_WIDTH: int = 1080
# Altura EXATA correspondente a VIDEO_WIDTH em 9:16 — usada como alvo fixo
# (não apenas como resultado "esperado" de um resize proporcional) para
# forçar TODO segmento de fundo a ter sempre a mesma altura em pixels. Ver
# `_redimensionar_para_vertical()` e `normalize_frame_size()`: sem isso,
# `clip.resize(width=VIDEO_WIDTH)` deixa a altura final a cargo do
# arredondamento interno do MoviePy a partir da altura ORIGINAL de cada
# vídeo de fundo — que varia de arquivo para arquivo — e diferentes
# trechos de B-roll (Fase 4) podiam terminar com alturas ligeiramente
# diferentes (ex.: 1918 vs 1921px) mesmo depois do crop 9:16. Isso não dava
# erro no crop/resize em si (cada segmento é internamente consistente) —
# só estourava depois, na composição final, quando um segmento posterior
# do vídeo concatenado (com sua própria altura) era desenhado sob máscaras/
# overlays construídos contra o tamanho do PRIMEIRO segmento
# (`largura_final, altura_final = fundo_com_vinheta.size`), causando
# exatamente `operands could not be broadcast together with shapes
# (1921,1080,3) (1918,1080,1)`.
VIDEO_HEIGHT: int = round(VIDEO_WIDTH / ASPECT_RATIO)
CROP_OFFSET_MAX_FRACTION: float = 0.35  # quanto do espaço sobrando o corte pode usar p/ não centralizar
SHORT_DURACAO_MAXIMA: float = 180.0  # segundos; limite de duração de um YouTube Short
DURACAO_MINIMA_SEGURANCA: float = 0.05  # segundos; piso usado contra timestamps/durações degeneradas

# --- Múltiplos B-rolls por vídeo (Fase 4) ---
# Em vez de um único fundo do início ao fim, o Short é dividido em trechos
# e cada trecho usa um vídeo de fundo diferente (com seu próprio Ken
# Burns) — ver `_definir_segmentos_broll()` / `_montar_fundo_multiplo()`.
BROLL_SEGMENTO_DURACAO_ALVO: float = 6.0  # segundos; duração alvo de cada trecho de B-roll
BROLL_SEGMENTO_DURACAO_MINIMA: float = 3.0  # segundos; nunca fecha um trecho final menor que isso sozinho
BROLL_MAX_SEGMENTOS: int = 6  # teto de trechos por vídeo (também o nº de candidatos pedidos ao MediaManager)
BROLL_MAX_TENTATIVAS_POR_SEGMENTO: int = 2  # candidatos alternativos testados por trecho antes de reaproveitar o último que funcionou
# Folga mínima (fim do vídeo de origem menos a duração que o trecho
# precisa) para variar o ponto inicial do corte em vez de sempre começar
# em 0s (Fase 2, item 12: evita sempre usar os mesmos primeiros segundos
# de um vídeo de fundo comprido — normalmente intro/logo/frame estático).
BROLL_FOLGA_MINIMA_PARA_VARIAR_INICIO: float = 1.0  # segundos

# --- Identidade visual (cor de destaque compartilhada) ---
# Uma ÚNICA cor de destaque usada tanto nas legendas quanto na barra de
# progresso, para que os dois elementos pareçam parte do mesmo projeto (um
# amarelo puro nas legendas e um dourado na barra, como era antes, lia como
# duas identidades visuais diferentes coexistindo por acaso).
ACCENT_COLOR_HEX: str = "#FFD100"   # dourado quente, usado no texto ativo
ACCENT_COLOR_RGB: Tuple[int, int, int] = (255, 209, 0)  # mesmo tom, para a barra

# --- Legendas sincronizadas por palavra (faster-whisper) ---
TRANSCRIPTION_ENGINE: str = "faster-whisper"
WHISPER_MODEL_SIZE: str = "small"  # bom equilíbrio precisão/velocidade em CPU
WHISPER_COMPUTE_TYPE: str = "int8"  # quantização int8: mais rápido e mais leve em CPU
WHISPER_LANGUAGE: str = "pt"
LEGEND_FONT: str = "DejaVu-Sans-Bold"
LEGEND_FONT_SIZE: int = 58
NORMAL_COLOR: str = "white"
ACTIVE_COLOR: str = ACCENT_COLOR_HEX
STROKE_COLOR: str = "black"
STROKE_WIDTH: int = 3
LEGEND_SHADOW_OFFSET: Tuple[int, int] = (3, 4)  # deslocamento (x, y) da sombra em px
LEGEND_SHADOW_OPACITY: float = 0.45
LEGEND_WIDTH_FRACTION: float = 0.82  # largura máxima da área de legenda (< 1 - 2*SAFE_AREA_SIDE, ver seção "Safe area" abaixo)
LEGEND_WORD_SPACING: int = 18  # espaço horizontal (px) entre palavras
LEGEND_LINE_SPACING: int = 12  # espaço vertical (px) entre linhas, se o grupo quebrar em 2
POP_SCALE: float = 1.08  # escala máxima do "pop" da palavra ativa (100% -> 108% -> 100%)
POP_DURATION: float = 0.22  # duração do pop, em segundos, ao ativar uma palavra
MIN_GROUP_WORDS: int = 3
MAX_GROUP_WORDS: int = 5
PAUSA_MINIMA_QUEBRA: float = 0.35  # segundos; pausa que sugere quebra natural de grupo

# --- Safe area (Fase 3) ---
# Todas as margens de segurança do Short centralizadas aqui, como frações
# da tela (0 a 1). Nenhum outro ponto do código deve definir uma margem
# de segurança "solta" — quem precisar de uma referência de posição usa
# estas constantes. Valores pensados para a UI real do YouTube Shorts:
# o topo costuma ter o nome do canal/ícones, a base tem título, botão de
# inscrição e a barra de descrição, e a lateral direita tem a coluna de
# curtir/comentar/compartilhar.
SAFE_AREA_TOP: float = 0.10     # topo: evita colidir com barra de progresso/notificações do app
SAFE_AREA_BOTTOM: float = 0.20  # base: evita título, inscrever-se e a barra de descrição do Shorts
SAFE_AREA_SIDE: float = 0.06    # laterais: evita a coluna de curtir/comentar/compartilhar à direita

# --- Animação de entrada/saída das legendas (Fase 3) ---
# Cada grupo de legenda entra com um fade + leve "scale-in" (nunca um
# bounce) e sai com um fade curto — sutil o bastante para não competir
# com o "pop" da palavra ativa, que continua acontecendo por cima disso.
LEGEND_ANIM_IN_DURATION: float = 0.16   # segundos; duração da entrada (fade + scale)
LEGEND_ANIM_OUT_DURATION: float = 0.12  # segundos; duração da saída (só fade, sem encolher)
LEGEND_ANIM_SCALE_START: float = 0.92   # escala inicial do "scale-in" padrão (92% -> 100%)

# --- Hook (Fase 3) ---
# Tratamento visual especial só para o PRIMEIRO grupo de legenda/trecho de
# B-roll do vídeo (os primeiros segundos, decisivos para retenção em
# Shorts): entrada de legenda um pouco mais pronunciada e um "punch" de
# zoom rápido no B-roll, que se resolve em `HOOK_ZOOM_PUNCH_DURATION`
# segundos — depois disso, o hook segue exatamente o mesmo Ken Burns
# contínuo do restante do vídeo.
HOOK_ANIM_SCALE_START: float = 0.86    # entrada do hook (mais forte que o padrão, ainda sem bounce)
HOOK_ZOOM_PUNCH: float = 1.06          # zoom extra somado só no início do primeiro B-roll
HOOK_ZOOM_PUNCH_DURATION: float = 0.6  # segundos; janela em que o "punch" decai até zero

# --- Edição dinâmica de vídeo (Ken Burns / zoom / pan) ---
KEN_BURNS_ZOOM_MAX: float = 1.03  # zoom lento e contínuo ao longo do vídeo inteiro
BLOCK_ZOOM_LEVELS: List[float] = [1.00, 1.05, 1.08, 1.03]  # varia a cada troca de legenda
PAN_MAX_FRACTION: float = 0.035  # deslocamento horizontal/vertical máx. (fração da tela)
ZOOM_TRANSICAO_DURACAO: float = 0.4  # segundos; suaviza a troca de nível de zoom entre grupos

# --- Fade de abertura/fechamento ---
FADE_TIME: float = 0.4  # segundos (entre 0.3 e 0.5, conforme especificado)

# --- Barra de progresso ---
BAR_HEIGHT: int = 5  # px (entre 5 e 8, conforme especificado; reduzido de 6 para menos presença)
BAR_COLOR: Tuple[int, int, int] = ACCENT_COLOR_RGB  # mesma cor de destaque das legendas
BAR_BACKGROUND_COLOR: Tuple[int, int, int] = (35, 35, 35)
BAR_OPACITY: float = 0.65  # reduzida de 0.9: a barra era o único elemento "sempre ligado" do vídeo

# --- Vinheta ---
VIGNETTE_INTENSITY: float = 0.14  # 0 (nenhuma) a 1 (forte); reduzida para ficar mais discreta

# --- Modo de diagnóstico (instrumentação da pipeline de vídeo) ---
# Quando DEBUG_RENDER=False (padrão), todo o custo é um único `if` por
# chamada — não abre arquivo, não salva PNG, não imprime nada.
DEBUG_RENDER: bool = False
DEBUG_RENDER_DIR: str = "debug_render"  # pasta onde os frames/logs de diagnóstico são salvos
DEBUG_RENDER_INSTANTE_FRACAO: float = 0.5  # em que ponto da duração salvar o frame (50% por padrão)

# --- Renderização ---
RENDER_PRESET: str = "fast"  # ~25% mais rápido que "medium" no mesmo bitrate, sem perda perceptível
RENDER_BITRATE: str = "8000k"
RENDER_THREADS: int = 4

# --- Áudio (mixagem: narração + música de fundo) ---
MUSICA_PATH: str = "musica.mp3"
MUSIC_VOLUME: float = 0.18  # ganho da música (baixo, para ficar discreta)
VOICE_VOLUME: float = 1.0  # ganho da narração (deve ficar sempre mais alta)
MUSIC_FADE_IN: float = 0.8  # segundos (entre 0.5 e 1.0)
MUSIC_FADE_OUT: float = 0.8  # segundos (entre 0.5 e 1.0)
MUSIC_LOOP: bool = True  # repete a música automaticamente se ela for mais curta
ENABLE_SOFT_LIMITER: bool = False  # compressão/saturação (tanh) é opcional; ver nota abaixo
VOICE_COMPRESSION_DRIVE: float = 1.35  # intensidade da saturação, só usada se ENABLE_SOFT_LIMITER=True
MUSIC_VOLUME_FALLBACK_FRACTION: float = 0.3  # fração de VOICE_VOLUME usada se MUSIC_VOLUME estiver mal configurado
AUDIO_LOUDNESS_TARGET_LUFS: float = -14.0
AUDIO_LOUDNESS_TRUE_PEAK_DBTP: float = -1.5
AUDIO_LOUDNESS_RANGE_LU: float = 11.0
AUDIO_LOUDNESS_TOLERANCE_LU: float = 1.0
