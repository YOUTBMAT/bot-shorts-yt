"""Provider local: serve arquivos de `assets/`."""

import os
from typing import List, Optional

from PIL import Image
from models.media import MediaItem
from services.media.base import MediaProvider, _validar_arquivo_video
from services.media.constantes import MEDIA_EXTENSOES_IMAGEM, MEDIA_EXTENSOES_VIDEO, MEDIA_IMAGENS_DIR, MEDIA_VIDEOS_DIR, VIDEO_FUNDO_PATH


class LocalMediaProvider(MediaProvider):
    """Fonte de mídia local: escaneia `assets/videos/` (com subpastas por
    tema) e `assets/imagens/`, e serve os arquivos encontrados. Migrado
    sem mudança de comportamento a partir do `MediaManager` da Fase 5 —
    toda a lógica de disco do projeto (antes espalhada dentro dele) agora
    mora aqui. É o único provider que sabe o que é um `os.walk`.

    Ignora `contexto` por completo: a busca é sempre "a biblioteca local
    inteira", não depende do roteiro.

    Escaneia cada pasta apenas uma vez por execução (cache em memória em
    `self._videos`/`self._imagens`); chamadas repetidas não tocam o disco
    de novo.
    """

    def __init__(
        self,
        pasta_videos: str = MEDIA_VIDEOS_DIR,
        pasta_imagens: str = MEDIA_IMAGENS_DIR,
    ) -> None:
        self.pasta_videos = pasta_videos
        self.pasta_imagens = pasta_imagens
        self._videos: Optional[List[MediaItem]] = None
        self._imagens: Optional[List[MediaItem]] = None

    # --- listagem (com cache em memória) --------------------------------
    def listar_videos(self, contexto: Optional[str] = None) -> List[MediaItem]:
        """Lista os vídeos válidos da biblioteca local. Se ela estiver
        vazia, cai de volta para o único arquivo legado `VIDEO_FUNDO_PATH`,
        se ele existir — um projeto que ainda não montou `assets/videos/`
        continua funcionando exatamente como antes, sem configuração
        extra."""
        if self._videos is not None:
            return self._videos

        videos = self._escanear(self.pasta_videos, MEDIA_EXTENSOES_VIDEO, "video")

        if not videos and os.path.exists(VIDEO_FUNDO_PATH) and self._validacao_leve(VIDEO_FUNDO_PATH):
            print(
                f"ℹ️ Biblioteca de mídia local vazia em '{self.pasta_videos}'; "
                f"usando o arquivo legado '{VIDEO_FUNDO_PATH}'."
            )
            videos = [MediaItem(caminho=VIDEO_FUNDO_PATH, categoria="legado", tipo="video")]

        self._videos = videos
        return self._videos

    def listar_imagens(self) -> List[MediaItem]:
        """Lista as imagens válidas da biblioteca local (escaneia só uma
        vez). Preparado para uso futuro — nada no pipeline atual consome
        imagens como fundo ainda. Não faz parte da interface
        `MediaProvider` (nenhum outro provider serve imagens ainda), então
        fica como método extra só do Local."""
        if self._imagens is None:
            self._imagens = self._escanear(self.pasta_imagens, MEDIA_EXTENSOES_IMAGEM, "imagem")
        return self._imagens

    def _escanear(self, pasta: str, extensoes: set, tipo: str) -> List[MediaItem]:
        itens: List[MediaItem] = []
        if not os.path.isdir(pasta):
            return itens

        for raiz, _subpastas, arquivos in os.walk(pasta):
            categoria = os.path.relpath(raiz, pasta)
            categoria = "" if categoria == "." else categoria
            for nome in arquivos:
                if os.path.splitext(nome)[1].lower() not in extensoes:
                    continue
                caminho = os.path.join(raiz, nome)
                if not self._validacao_leve(caminho):
                    continue
                itens.append(MediaItem(caminho=caminho, categoria=categoria, tipo=tipo))

        return itens

    # --- validação --------------------------------------------------------
    def _validacao_leve(self, caminho: str) -> bool:
        """Validação barata, aplicada a TODA a biblioteca durante o escaneio:
        só confirma que o arquivo existe e não está vazio. Não abre o vídeo
        (isso seria caro demais para repetir em toda a biblioteca)."""
        try:
            return os.path.getsize(caminho) > 0
        except OSError:
            return False

    def validar_video(self, item: MediaItem) -> bool:
        return _validar_arquivo_video(item.caminho)

    def validar_imagem(self, item: MediaItem) -> bool:
        """Validação completa de imagem — mesmo princípio: só é chamada no
        candidato sorteado, usando PIL (já é dependência do projeto)."""
        try:
            with Image.open(item.caminho) as img:
                img.verify()
            return True
        except Exception:
            return False
