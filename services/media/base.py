"""Contrato `MediaProvider` e validação de arquivo de vídeo compartilhada."""

import os
from abc import ABC, abstractmethod
from typing import List, Optional

from moviepy.editor import VideoFileClip
from models.media import MediaItem
from services.media.constantes import MEDIA_RESOLUCAO_MINIMA_MENOR_LADO, MEDIA_VIDEO_DURACAO_MINIMA


class MediaProvider(ABC):
    """Contrato único que qualquer fonte de mídia deve implementar (Local,
    Pexels, Pixabay, ...). Responsabilidade única: fornecer mídia — listar
    candidatos e validar/descartar o candidato escolhido. Nada mais: não
    decide QUAL escolher, não guarda histórico de uso entre execuções, não
    sabe nada do resto do pipeline. Isso é trabalho do `MediaManager`.
    """

    @abstractmethod
    def listar_videos(self, contexto: Optional[str] = None) -> List[MediaItem]:
        """Retorna candidatos a vídeo de fundo, já prontos para uso (ex.:
        já baixados e em disco, no caso de um provider remoto).

        `contexto` é opcional: providers que precisam de mais informação
        para buscar mídia relevante (ex.: o roteiro do vídeo, usado pelo
        PexelsMediaProvider para gerar palavras-chave de busca) o recebem
        aqui. Providers que não precisam (ex.: Local) simplesmente o
        ignoram — a assinatura é a mesma para todos.
        """

    @abstractmethod
    def validar_video(self, item: MediaItem) -> bool:
        """Validação completa (cara: abre o arquivo de verdade) do
        candidato JÁ escolhido pelo MediaManager — nunca é chamada em toda
        a lista de candidatos, só no vencedor do sorteio."""

    def descartar(self, item: MediaItem) -> None:
        """Hook opcional: o provider pode reagir a um descarte (ex.: um
        candidato passou na validação leve mas falhou de verdade durante a
        renderização). Default: nada a fazer — sobrescrito só por quem
        precisa (ex.: PexelsMediaProvider invalida o cache do item)."""
        return None

    def listar_videos_contextual(
        self,
        texto: str,
        duracao_alvo: float,
        ids_evitar: Optional[set] = None,
        contexto: str = "",
        consultas_visuais_en: Optional[List[str]] = None,
    ) -> List[MediaItem]:
        """Hook opcional (Fase 2 — B-roll contextual por trecho): providers
        capazes de gerar candidatos relevantes para um TRECHO específico da
        narração (não o roteiro inteiro) sobrescrevem isto, tipicamente
        gerando uma cascata de queries a partir de `texto` e pontuando os
        resultados (relevância/qualidade/orientação/duração/diversidade).

        `ids_evitar` é o conjunto de identificadores (aqui, caminhos de
        arquivo) já usados em OUTROS trechos deste mesmo Short — usado
        para preferir diversidade visual entre cenas, nunca para excluir
        de forma absoluta (ver `_pontuar_candidato_broll`).

        Default: delega para `listar_videos(texto)` — o mesmo
        comportamento de antes da Fase 2, sem quebrar nenhum provider que
        não sabe (ou não precisa saber) trabalhar por trecho — caso do
        `LocalMediaProvider`, que ignora `contexto`/`texto` de qualquer
        forma."""
        return self.listar_videos(texto)


def _validar_arquivo_video(caminho: str) -> bool:
    """Validação completa de um arquivo de vídeo, compartilhada por todos
    os MediaProviders (Fase 5): existe, abre de verdade, tem duração
    mínima, tem resolução adequada e consegue decodificar pelo menos um
    frame de verdade (não só ler os metadados do header). Extraída como
    função solta (em vez de método duplicado em cada provider) porque a
    lógica é idêntica independente de o arquivo ter vindo do disco local
    ou de um download do Pexels — só muda de onde o arquivo chegou até
    aqui.

    Qualquer falha aqui (arquivo ausente, corrompido, curto demais,
    pequeno demais ou sem frames decodificáveis) faz o candidato ser
    descartado pelo `MediaManager` SEM entrar no histórico — ver
    `MediaManager._escolher_de()`."""
    try:
        if not os.path.isfile(caminho) or os.path.getsize(caminho) <= 0:
            return False
    except OSError:
        return False

    clip = None
    valido = False
    try:
        clip = VideoFileClip(caminho)

        if not clip.duration or clip.duration < MEDIA_VIDEO_DURACAO_MINIMA:
            return False

        largura, altura = clip.size
        if not largura or not altura or min(largura, altura) < MEDIA_RESOLUCAO_MINIMA_MENOR_LADO:
            return False

        # "possui frames válidos": força a decodificação de verdade de um
        # frame (não só a leitura dos metadados do header, que podem estar
        # ok mesmo num arquivo com payload corrompido/truncado).
        clip.get_frame(min(0.1, clip.duration / 2))
        valido = True
    except Exception:
        valido = False
    finally:
        if clip is not None:
            try:
                clip.close()
            except Exception:
                valido = False

    return valido
