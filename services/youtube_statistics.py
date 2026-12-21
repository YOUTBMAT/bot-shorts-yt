"""Coleta estatísticas públicas dos vídeos sem autenticação OAuth."""

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List

import requests

from services.metricas import METRICAS_PATH, registrar_estatisticas_youtube

LOG = logging.getLogger(__name__)

ESTADO_PUBLICACAO_PATH = "estado_publicacao.json"
YOUTUBE_API_KEY_ENV = "YOUTUBE_API_KEY"
YOUTUBE_VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"
MAX_IDS_POR_CHAMADA = 50
TIMEOUT_S = 20


def _ids_do_estado(caminho: str) -> List[str]:
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            estado = json.load(arquivo)
    except (OSError, ValueError) as err:
        LOG.warning("Coleta de estatísticas ignorada: estado de publicação indisponível (%s).", type(err).__name__)
        return []

    publicacoes = estado.get("publicacoes") if isinstance(estado, dict) else None
    if not isinstance(publicacoes, dict):
        LOG.warning("Coleta de estatísticas ignorada: formato inválido no estado de publicação.")
        return []

    ids = []
    vistos = set()
    for publicacao in publicacoes.values():
        if not isinstance(publicacao, dict):
            continue
        video_id = publicacao.get("video_id")
        if isinstance(video_id, str) and video_id.strip() and video_id.strip() not in vistos:
            video_id = video_id.strip()
            vistos.add(video_id)
            ids.append(video_id)
    return ids


def _contagem(valor: Any):
    if isinstance(valor, bool):
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def _registro_video(video_id: str, item: Dict[str, Any], data_utc: str) -> Dict[str, Any]:
    estatisticas = item.get("statistics")
    if not isinstance(estatisticas, dict):
        estatisticas = {}
    registro = {
        "video_id": video_id,
        "data": data_utc,
        "views": _contagem(estatisticas.get("viewCount")),
        "likes": _contagem(estatisticas.get("likeCount")),
        "comentarios": _contagem(estatisticas.get("commentCount")),
    }
    status = item.get("status")
    if isinstance(status, dict) and isinstance(status.get("privacyStatus"), str):
        registro["privacyStatus"] = status["privacyStatus"]
    return registro


def coletar_estatisticas_publicas(
    estado_path: str = ESTADO_PUBLICACAO_PATH,
    metricas_path: str = METRICAS_PATH,
) -> None:
    """Consulta vídeos.list em lotes; falhas da coleta não são tratadas como falhas de publicação."""
    api_key = os.environ.get(YOUTUBE_API_KEY_ENV, "").strip()
    if not api_key:
        LOG.warning("Coleta de estatísticas ignorada: YOUTUBE_API_KEY não configurada.")
        return

    video_ids = _ids_do_estado(estado_path)
    if not video_ids:
        LOG.info("Coleta de estatísticas ignorada: nenhum video_id no estado de publicação.")
        return

    registros = []
    for inicio in range(0, len(video_ids), MAX_IDS_POR_CHAMADA):
        lote = video_ids[inicio:inicio + MAX_IDS_POR_CHAMADA]
        try:
            resposta = requests.get(
                YOUTUBE_VIDEOS_URL,
                params={
                    "part": "statistics,status",
                    "id": ",".join(lote),
                    "key": api_key,
                },
                timeout=TIMEOUT_S,
            )
            resposta.raise_for_status()
            payload = resposta.json()
            if not isinstance(payload, dict) or not isinstance(payload.get("items", []), list):
                raise ValueError("formato inválido na resposta da API")
        except requests.RequestException as err:
            status_http = getattr(getattr(err, "response", None), "status_code", None)
            detalhe = f" HTTP {status_http}" if status_http else ""
            LOG.warning(
                "Falha na coleta de estatísticas do YouTube (%s%s); a publicação continua.",
                type(err).__name__,
                detalhe,
            )
            continue
        except ValueError as err:
            LOG.warning(
                "Resposta inválida na coleta de estatísticas do YouTube (%s); a publicação continua.",
                type(err).__name__,
            )
            continue

        data_utc = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        encontrados = {}
        for item in payload.get("items", []):
            if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"] in lote:
                encontrados.setdefault(item["id"], item)
        for video_id in lote:
            item = encontrados.get(video_id)
            if item is None:
                registros.append({
                    "video_id": video_id,
                    "data": data_utc,
                    "status": "indisponivel",
                })
            else:
                registros.append(_registro_video(video_id, item, data_utc))

    try:
        registrar_estatisticas_youtube(registros, metricas_path)
    except Exception as err:
        LOG.warning(
            "Não foi possível gravar estatísticas do YouTube (%s); a publicação continua.",
            type(err).__name__,
        )
