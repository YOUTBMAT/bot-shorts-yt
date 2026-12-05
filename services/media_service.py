"""Fachada de compatibilidade: a implementação vive em `services/media/`."""

from models.media import (  # noqa: F401
    ArquivoEstadoInvalidoError,
    MediaItem,
    escrever_json_atomico,
    ler_json_versionado,
)

from services.media.constantes import (  # noqa: F401
    ASPECT_RATIO,
    VIDEO_FUNDO_PATH,
    PALAVRAS_INSEPARAVEIS,
    _normalizar_termo_visual,
    BROLL_CANDIDATOS_POR_TRECHO_ALVO,
    BROLL_MAX_QUERIES_POR_TRECHO,
    BROLL_PESO_RELEVANCIA,
    BROLL_PESO_QUALIDADE,
    BROLL_PESO_ORIENTACAO,
    BROLL_PESO_DURACAO,
    BROLL_PESO_DIVERSIDADE,
    BROLL_SCORE_MINIMO,
    VERSAO_ARQUIVOS_ESTADO,
    PEXELS_LICENCA,
    MEDIA_FALLBACKS_TAMANHO,
    MEDIA_VIDEOS_DIR,
    MEDIA_IMAGENS_DIR,
    MEDIA_EXTENSOES_VIDEO,
    MEDIA_EXTENSOES_IMAGEM,
    MEDIA_VIDEO_DURACAO_MINIMA,
    MEDIA_RESOLUCAO_MINIMA_MENOR_LADO,
    MEDIA_HISTORICO_PATH,
    MEDIA_HISTORICO_TAMANHO,
    MEDIA_MAX_TENTATIVAS,
    PEXELS_API_KEY_ENV_VAR,
    PEXELS_API_URL,
    PEXELS_MAX_RESULTS,
    PEXELS_MAX_DOWNLOADS,
    PEXELS_MAX_DOWNLOADS_POR_TRECHO,
    PEXELS_MIN_DOWNLOADS_DESEJADOS,
    PEXELS_TIMEOUT_SECONDS,
    PEXELS_ORIENTACAO,
    PEXELS_FPS_PREFERIDO,
    PEXELS_RESOLUCAO_PREFERIDA,
    MIN_WIDTH,
    PEXELS_USER_AGENT,
    CACHE_DIR,
    CACHE_METADATA_PATH,
    CACHE_TTL_HOURS,
    MAX_PALAVRAS_CHAVE_PESQUISA,
    PEXELS_MIN_PALAVRA_LEN,
    STOPWORDS_PESQUISA,
    PEXELS_PALAVRAS_ABSTRATAS,
)
from services.media.vocabulario import (  # noqa: F401
    TERMOS_VISUAIS_PT_EN,
    CONCEITOS_CONTEXTUAIS_PT_EN,
    PEXELS_QUERIES_FALLBACK_GENERICAS,
)
from services.media.base import (  # noqa: F401
    MediaProvider,
    _validar_arquivo_video,
)
from services.media.local import (  # noqa: F401
    LocalMediaProvider,
)
from services.media.scoring import (  # noqa: F401
    _componentes_score_candidato_broll,
    _pontuar_candidato_broll,
)
from services.media.pexels_cache import (  # noqa: F401
    PexelsCacheMixin,
)
from services.media.queries import (  # noqa: F401
    PexelsQueriesMixin,
)
from services.media.pexels_api import (  # noqa: F401
    PexelsMediaProvider,
)
from services.media.manager import (  # noqa: F401
    MediaManager,
    _criar_media_manager,
)
