import io
import os
import unittest
from contextlib import redirect_stdout
from unittest import mock

import requests

from services import notificacao_service as notificacao


class NotificacaoServiceTest(unittest.TestCase):
    def test_sem_url_nao_faz_requisicao(self):
        with mock.patch.dict(os.environ, {notificacao.WEBHOOK_ENV: ""}), mock.patch.object(
            notificacao.requests, "post"
        ) as post:
            notificacao.notificar_resultado({"resultado": "sucesso"})
        post.assert_not_called()

    def test_sucesso_envia_titulo_link_e_duracao(self):
        url = "https://example.invalid/webhook"
        resposta = mock.Mock()
        with mock.patch.dict(os.environ, {notificacao.WEBHOOK_ENV: url}), mock.patch.object(
            notificacao.requests, "post", return_value=resposta
        ) as post:
            notificacao.notificar_resultado(
                {"resultado": "sucesso", "duracao_total_s": 12.5}, "Título", "video-123"
            )
        post.assert_called_once_with(
            url,
            json={"content": "✅ Short publicado\nTítulo: Título\nDuração: 12.5s\nVídeo: https://youtu.be/video-123"},
            timeout=notificacao.WEBHOOK_TIMEOUT_S,
        )
        resposta.raise_for_status.assert_called_once_with()

    def test_agendamento_inclui_link_e_horarios_local_e_utc(self):
        conteudo = notificacao._mensagem(
            {
                "resultado": "sucesso",
                "publicacao": {
                    "status": "AGENDADO",
                    "publish_at": "2026-12-13T21:00:00Z",
                },
            },
            "Título",
            "video-123",
        )
        self.assertIn("Short agendado", conteudo)
        self.assertIn("13/12/2026 18:00 America/Sao_Paulo", conteudo)
        self.assertIn("UTC 2026-12-13 21:00", conteudo)
        self.assertIn("https://youtu.be/video-123", conteudo)

    def test_agendamento_existente_e_conflito_sao_notificados(self):
        conteudo = notificacao._mensagem(
            {
                "publicacao": {
                    "status": "AGENDADO",
                    "publish_at": "2026-12-13T21:00:00Z",
                    "publish_at_solicitado": "2026-12-14T21:00:00Z",
                    "reutilizada": True,
                    "colisao_agendamento": True,
                },
            },
            "Título",
            "video-123",
        )
        self.assertIn("nenhum upload novo", conteudo)
        self.assertIn("Horário desta execução", conteudo)
        self.assertIn("https://youtu.be/video-123", conteudo)

    def test_falha_identifica_etapa_sem_expor_mensagem_bruta(self):
        url = "https://example.invalid/webhook"
        with mock.patch.dict(os.environ, {notificacao.WEBHOOK_ENV: url}), mock.patch.object(
            notificacao.requests, "post"
        ) as post:
            notificacao.notificar_resultado(
                {
                    "resultado": "falha",
                    "duracao_total_s": 4.0,
                    "etapas": [
                        {"etapa": "🧠 Gemini", "resultado": "falha", "categoria": "rede", "erro": "private"}
                    ],
                }
            )
        content = post.call_args.kwargs["json"]["content"]
        self.assertIn("Etapa: 🧠 Gemini", content)
        self.assertIn("Categoria: rede", content)
        self.assertNotIn("private", content)

    def test_falha_de_webhook_avisa_sem_expor_url(self):
        url = "https://example.invalid/webhook/secret-token"
        out = io.StringIO()
        with mock.patch.dict(os.environ, {notificacao.WEBHOOK_ENV: url}), mock.patch.object(
            notificacao.requests, "post", side_effect=requests.Timeout(url)
        ):
            with redirect_stdout(out):
                notificacao.notificar_resultado({"resultado": "sucesso"})
        self.assertIn("Timeout", out.getvalue())
        self.assertNotIn(url, out.getvalue())
        self.assertNotIn("secret-token", out.getvalue())


if __name__ == "__main__":
    unittest.main()
