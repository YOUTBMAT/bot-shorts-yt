"""Notificações opcionais do resultado da execução por webhook."""

import os
from typing import Any, Dict, Optional

import requests

WEBHOOK_ENV = "SHORTS_WEBHOOK_URL"
WEBHOOK_TIMEOUT_S = 10
WEBHOOK_MAX_CONTENT = 1900


def _mensagem(resumo: Dict[str, Any], titulo: Optional[str], video_id: Optional[str]) -> str:
    duracao = float(resumo.get("duracao_total_s", 0.0) or 0.0)
    if resumo.get("resultado") == "sucesso":
        linhas = [
            "✅ Short publicado",
            f"Título: {(titulo or 'não informado')[:300]}",
            f"Duração: {duracao:.1f}s",
        ]
        if video_id:
            linhas.append(f"Vídeo: https://youtu.be/{video_id}")
        return "\n".join(linhas)[:WEBHOOK_MAX_CONTENT]

    falha = next(
        (etapa for etapa in resumo.get("etapas", []) if etapa.get("resultado") == "falha"),
        None,
    )
    etapa = falha.get("etapa", "desconhecida") if falha else "desconhecida"
    categoria = falha.get("categoria", "desconhecido") if falha else "desconhecido"
    return (
        f"❌ Execução falhou\nEtapa: {etapa}\nCategoria: {categoria}\nDuração: {duracao:.1f}s"
    )[:WEBHOOK_MAX_CONTENT]


def notificar_resultado(
    resumo: Dict[str, Any], titulo: Optional[str] = None, video_id: Optional[str] = None
) -> None:
    """Envia um aviso compatível com webhooks Discord; falha de aviso não altera o pipeline."""
    url = os.environ.get(WEBHOOK_ENV, "").strip()
    if not url:
        return

    try:
        resposta = requests.post(url, json={"content": _mensagem(resumo, titulo, video_id)}, timeout=WEBHOOK_TIMEOUT_S)
        resposta.raise_for_status()
    except requests.RequestException as err:
        print(f"⚠️ Webhook: notificação não enviada ({type(err).__name__}).")
