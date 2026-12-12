"""Notificações opcionais do resultado da execução por webhook."""

import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import requests

from services.youtube_service import FUSO_PUBLICACAO

WEBHOOK_ENV = "SHORTS_WEBHOOK_URL"
WEBHOOK_TIMEOUT_S = 10
WEBHOOK_MAX_CONTENT = 1900


def _formatar_horario_publicacao(valor: str) -> str:
    instante = datetime.fromisoformat(valor.replace("Z", "+00:00"))
    if instante.tzinfo is None:
        raise ValueError("publish_at sem fuso horário")
    local = instante.astimezone(FUSO_PUBLICACAO)
    utc = instante.astimezone(timezone.utc)
    return (
        f"{local:%d/%m/%Y %H:%M} America/Sao_Paulo"
        f" (UTC {utc:%Y-%m-%d %H:%M})"
    )


def _mensagem(resumo: Dict[str, Any], titulo: Optional[str], video_id: Optional[str]) -> str:
    duracao = float(resumo.get("duracao_total_s", 0.0) or 0.0)
    publicacao = resumo.get("publicacao")
    if not isinstance(publicacao, dict):
        publicacao = {}
    status = publicacao.get("status")

    if status == "AGENDADO":
        if publicacao.get("colisao_agendamento"):
            linhas = ["⚠️ Short já agendado; nenhum upload novo foi feito"]
        elif publicacao.get("reutilizada"):
            linhas = ["ℹ️ Short já estava agendado"]
        else:
            linhas = ["✅ Short agendado"]
        linhas.extend([
            f"Título: {(titulo or 'não informado')[:300]}",
            f"Publicação: {_formatar_horario_publicacao(publicacao['publish_at'])}",
        ])
        solicitado = publicacao.get("publish_at_solicitado")
        if publicacao.get("colisao_agendamento") and solicitado:
            linhas.append(f"Horário desta execução: {_formatar_horario_publicacao(solicitado)}")
        if video_id:
            linhas.append(f"Vídeo: https://youtu.be/{video_id}")
        return "\n".join(linhas)[:WEBHOOK_MAX_CONTENT]

    if status == "PRIVADO":
        cabecalho = "ℹ️ Short já estava privado" if publicacao.get("reutilizada") else "🔒 Short enviado como privado"
        linhas = [cabecalho, f"Título: {(titulo or 'não informado')[:300]}"]
        if video_id:
            linhas.append(f"Vídeo: https://youtu.be/{video_id}")
        return "\n".join(linhas)[:WEBHOOK_MAX_CONTENT]

    if status == "PUBLICADO" and publicacao.get("reutilizada"):
        linhas = ["ℹ️ Short já estava publicado", f"Título: {(titulo or 'não informado')[:300]}"]
        if video_id:
            linhas.append(f"Vídeo: https://youtu.be/{video_id}")
        return "\n".join(linhas)[:WEBHOOK_MAX_CONTENT]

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
