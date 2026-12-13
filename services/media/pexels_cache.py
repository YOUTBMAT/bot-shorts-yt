"""Cache/metadata/proveniência do Pexels, como mixin do provider."""

import os
import time
from typing import Dict, List, Optional

from models.media import ArquivoEstadoInvalidoError, MediaItem, escrever_json_atomico, ler_json_versionado
from services.media.constantes import CACHE_TTL_HOURS, MEDIA_FALLBACKS_TAMANHO, PEXELS_LICENCA, VERSAO_ARQUIVOS_ESTADO

BLACK_INTERVAL_CACHE_VERSION = 1


class PexelsCacheMixin:
    """Metadata em disco, validade do cache, proveniência e limpeza. Usa atributos definidos em `PexelsMediaProvider.__init__`."""

    # --- cache / metadata ---------------------------------------------------
    def _carregar_metadata(self) -> Dict[str, dict]:
        """Lê o metadata do cache. Formato atual: {"versao": 1, "videos": {...}, "fallbacks": [...]};
        formato antigo (sem "versao"): dict plano id -> entrada, migrado em memória.
        Arquivo corrompido/versão futura levanta erro claro (nada de cache vazio silencioso)."""
        dados, versao = ler_json_versionado(self.metadata_path, "Pexels cache", VERSAO_ARQUIVOS_ESTADO)
        self._fallbacks = []
        self._analises_pretos: Dict[str, dict] = {}
        if dados is None:
            return {}
        if not isinstance(dados, dict):
            raise ArquivoEstadoInvalidoError(f"Pexels cache: formato inválido em '{self.metadata_path}'.")
        if versao == 0:
            videos = dados
        else:
            videos = dados.get("videos")
            if not isinstance(videos, dict):
                raise ArquivoEstadoInvalidoError(f"Pexels cache: campo 'videos' inválido em '{self.metadata_path}'.")
            fallbacks = dados.get("fallbacks", [])
            self._fallbacks = [f for f in fallbacks if isinstance(f, dict)] if isinstance(fallbacks, list) else []
            analises = dados.get("analises_pretos", {})
            if isinstance(analises, dict):
                self._analises_pretos = {
                    str(video_id): analise
                    for video_id, analise in analises.items()
                    if isinstance(analise, dict)
                }
        return {video_id: entrada for video_id, entrada in videos.items() if isinstance(entrada, dict)}

    def _salvar_metadata(self) -> None:
        temporario = self.metadata_path + ".tmp"
        try:
            os.makedirs(os.path.dirname(self.metadata_path) or ".", exist_ok=True)
            escrever_json_atomico(
                self.metadata_path,
                {
                    "versao": VERSAO_ARQUIVOS_ESTADO,
                    "videos": self._metadata,
                    "fallbacks": getattr(self, "_fallbacks", [])[-MEDIA_FALLBACKS_TAMANHO:],
                    "analises_pretos": getattr(self, "_analises_pretos", {}),
                },
            )
        except OSError as err:
            # Nunca derruba a execução por causa do cache — é só uma
            # otimização de banda/quota, não uma etapa crítica.
            print(f"⚠️ Pexels: não foi possível salvar cache ({err}); seguindo sem persistir.")
            if os.path.exists(temporario):
                try:
                    os.remove(temporario)
                except OSError as cleanup_err:
                    print(f"⚠️ Pexels: não foi possível limpar '{temporario}' ({cleanup_err}).")

    @staticmethod
    def _proveniencia(video: dict) -> dict:
        """Fonte da mídia (Pexels License exige só boa prática de crédito, mas guardamos tudo)."""
        usuario = video.get("user") if isinstance(video.get("user"), dict) else {}
        return {
            "fonte": "Pexels",
            "id": str(video.get("id")),
            "url": video.get("url"),
            "autor": usuario.get("name"),
            "autor_url": usuario.get("url"),
            "licenca": PEXELS_LICENCA,
        }

    def registrar_fallback(self, texto: str, motivo: str) -> None:
        """Guarda no metadata qual trecho caiu no fundo neutro e por quê."""
        if not hasattr(self, "_fallbacks"):
            self._fallbacks = []
        self._fallbacks.append({"trecho": (texto or "")[:120], "motivo": motivo, "em": time.time()})
        self.ultimo_motivo_fallback = motivo
        self._salvar_metadata()

    def proveniencia_de(self, caminho: str) -> Optional[dict]:
        for entrada in self._metadata.values():
            if entrada.get("caminho") == caminho and isinstance(entrada.get("fonte"), dict):
                return entrada["fonte"]
        return None

    def obter_analise_pretos(self, caminho: str, duracao: float) -> Optional[List[dict]]:
        video_id = self._video_id_para_caminho(caminho)
        if video_id is None:
            return None
        analise = getattr(self, "_analises_pretos", {}).get(video_id)
        if not isinstance(analise, dict):
            return None
        try:
            stat = os.stat(caminho)
            valida = (
                analise.get("versao") == BLACK_INTERVAL_CACHE_VERSION
                and analise.get("largura") == 160
                and analise.get("d") == 0.1
                and analise.get("pix_th") == 0.10
                and analise.get("duracao_s") == round(duracao, 3)
                and analise.get("tamanho") == stat.st_size
                and analise.get("mtime_ns") == stat.st_mtime_ns
                and isinstance(analise.get("intervalos"), list)
            )
        except OSError:
            return None
        return analise["intervalos"] if valida else None

    def salvar_analise_pretos(self, caminho: str, duracao: float, intervalos: List[dict]) -> None:
        video_id = self._video_id_para_caminho(caminho)
        if video_id is None:
            return
        stat = os.stat(caminho)
        if not hasattr(self, "_analises_pretos"):
            self._analises_pretos = {}
        self._analises_pretos[video_id] = {
            "versao": BLACK_INTERVAL_CACHE_VERSION,
            "largura": 160,
            "d": 0.1,
            "pix_th": 0.10,
            "duracao_s": round(duracao, 3),
            "tamanho": stat.st_size,
            "mtime_ns": stat.st_mtime_ns,
            "intervalos": intervalos,
        }
        self._salvar_metadata()

    def _video_id_para_caminho(self, caminho: str) -> Optional[str]:
        for video_id, entrada in self._metadata.items():
            if entrada.get("caminho") == caminho:
                return str(video_id)
        return None

    def _caminho_dentro_do_cache(self, caminho: object) -> Optional[str]:
        if not isinstance(caminho, str) or not caminho:
            return None
        caminho_absoluto = os.path.abspath(caminho)
        raiz_cache = os.path.realpath(self.cache_dir)
        try:
            if os.path.commonpath((raiz_cache, os.path.realpath(caminho_absoluto))) != raiz_cache:
                return None
        except ValueError:
            return None
        return caminho_absoluto

    def _cache_valido(self, entrada: dict) -> bool:
        if not isinstance(entrada, dict):
            return False
        caminho = entrada.get("caminho")
        baixado_em = entrada.get("baixado_em", 0)
        caminho_cache = self._caminho_dentro_do_cache(caminho)
        if (
            caminho_cache is None
            or not isinstance(baixado_em, (int, float))
            or not os.path.isfile(caminho_cache)
        ):
            return False
        idade_horas = (time.time() - baixado_em) / 3600
        return 0 <= idade_horas < CACHE_TTL_HOURS

    def _videos_em_cache_validos(self) -> List[MediaItem]:
        """Retorna os itens de cache ainda válidos e, de quebra, expurga do
        metadata (em memória) as entradas expiradas ou com arquivo
        ausente — a remoção efetiva do arquivo em disco fica a cargo de
        `limpar_cache_expirado()`, chamado ao final da execução."""
        validos: List[MediaItem] = []
        for video_id, entrada in list(self._metadata.items()):
            if self._cache_valido(entrada):
                validos.append(
                    MediaItem(caminho=entrada["caminho"], categoria="pexels/cache", tipo="video")
                )
        return validos

    def descartar(self, item: MediaItem) -> None:
        """Remove do metadata (não do disco — isso é papel de
        `limpar_cache_expirado()`) qualquer entrada apontando para este
        arquivo, e marca o(s) ID(s) correspondente(s) na blacklist desta
        execução — para que não seja reoferecido nem nesta execução (via
        nova busca) nem na próxima (via cache, já que saiu do metadata)."""
        alterado = False
        for video_id, entrada in list(self._metadata.items()):
            if entrada.get("caminho") == item.caminho:
                self._metadata.pop(video_id, None)
                self._rejeitados_nesta_execucao.add(video_id)
                alterado = True
        if alterado:
            self._salvar_metadata()

    # --- limpeza (pensada para o runner efêmero do GitHub Actions) --------
    def limpar_cache_expirado(self) -> None:
        """Remove do disco (e do metadata) qualquer arquivo cujo cache já
        expirou (> CACHE_TTL_HOURS) e qualquer `.part` órfão de downloads
        interrompidos. Chamado ao final da execução (`main()`) para não
        acumular espaço em disco entre execuções do runner."""
        for video_id, entrada in list(self._metadata.items()):
            if not self._cache_valido(entrada):
                caminho_cache = self._caminho_dentro_do_cache(entrada.get("caminho"))
                if caminho_cache and os.path.exists(caminho_cache):
                    try:
                        os.remove(caminho_cache)
                    except OSError as err:
                        print(f"⚠️ Pexels: não foi possível remover cache expirado '{caminho_cache}' ({err}).")
                self._metadata.pop(video_id, None)

        if os.path.isdir(self.cache_dir):
            caminhos_referenciados = {
                caminho_cache
                for entrada in self._metadata.values()
                if (caminho_cache := self._caminho_dentro_do_cache(entrada.get("caminho")))
            }
            for nome in os.listdir(self.cache_dir):
                caminho = os.path.abspath(os.path.join(self.cache_dir, nome))
                if os.path.isfile(caminho) and (
                    nome.endswith((".part", ".tmp"))
                    or (nome.endswith(".mp4") and caminho not in caminhos_referenciados)
                ):
                    try:
                        os.remove(caminho)
                    except OSError as err:
                        print(f"⚠️ Pexels: não foi possível limpar arquivo órfão '{caminho}' ({err}).")

        self._salvar_metadata()
