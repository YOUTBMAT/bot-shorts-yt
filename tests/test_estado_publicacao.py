import json
import os
import tempfile
import unittest
from datetime import datetime
from unittest import mock

from googleapiclient.errors import HttpError
from requests.exceptions import ConnectionError

from services import youtube_service as yt


class _Resp:
    status = 403
    reason = "Forbidden"


class EstadoPublicacaoTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.estado = os.path.join(self.dir.name, "estado.json")
        self.video = os.path.join(self.dir.name, "v.mp4")
        with open(self.video, "wb") as f:
            f.write(b"x")
        for p in (
            mock.patch.object(yt, "ESTADO_PUBLICACAO_PATH", self.estado),
            mock.patch.dict(os.environ, {
                "YOUTUBE_TOKEN_JSON": json.dumps({"token": "SEGREDO123"}),
                yt.MODO_PUBLICACAO_ENV: "public",
                yt.HORARIO_PUBLICACAO_ENV: "18:00",
                yt.ANTECEDENCIA_PUBLICACAO_ENV: "24",
            }),
            mock.patch.object(yt.Credentials, "from_authorized_user_info"),
            mock.patch.object(yt, "MediaFileUpload"),
            mock.patch("builtins.print"),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.build = mock.patch.object(yt, "build").start()
        self.addCleanup(mock.patch.stopall)
        self.execute = self.build.return_value.videos.return_value.insert.return_value.execute

    def _estado(self):
        with open(self.estado, encoding="utf-8") as f:
            return json.load(f)["publicacoes"]

    def _hash(self, roteiro):
        import hashlib
        return hashlib.sha256(roteiro.encode()).hexdigest()

    def test_sucesso_grava_publicado_e_em_andamento_antes(self):
        vistos = []
        def execute():
            vistos.append(self._estado()[self._hash("r")]["status"])
            return {"id": "abc", "status": {"privacyStatus": "public"}}
        self.execute.side_effect = execute
        resultado = yt.fazer_upload_youtube(self.video, "t", "r")
        self.assertEqual((resultado.video_id, resultado.status), ("abc", "PUBLICADO"))
        self.assertEqual(vistos, ["EM_ANDAMENTO"])
        self.assertEqual(self._estado()[self._hash("r")], {"status": "PUBLICADO", "video_id": "abc"})
        self.assertFalse(os.path.exists(self.estado + ".tmp"))

    def test_erro_grava_falha_e_nao_vaza_token(self):
        self.execute.side_effect = ValueError("bad SEGREDO123")
        with self.assertRaises(RuntimeError) as ctx:
            yt.fazer_upload_youtube(self.video, "t", "r")
        self.assertNotIn("SEGREDO123", str(ctx.exception))
        # Erro não-HTTP = upload ambíguo: mantém EM_ANDAMENTO para não republicar.
        self.assertEqual(self._estado()[self._hash("r")]["status"], "EM_ANDAMENTO")
        self.assertIn("AMBÍGUO", str(ctx.exception))

    def test_http_error_mensagem_acionavel(self):
        self.execute.side_effect = HttpError(_Resp(), b"{}")
        with self.assertRaises(RuntimeError) as ctx:
            yt.fazer_upload_youtube(self.video, "t", "r")
        self.assertEqual(self._estado()[self._hash("r")]["status"], "FALHA")
        self.assertIn("HTTP 403", str(ctx.exception))
        self.assertIn("cota", str(ctx.exception))

    def test_redige_query_key_e_authorization_em_erro_requests(self):
        chave = "fake-api-key-value"
        token = "fake-bearer-token"
        url = f"https://example.invalid/api?key={chave}&q=test"
        erro = ConnectionError(f"Falha em {url}; Authorization: Bearer {token}")

        mensagem = yt._mensagem_erro_upload(erro, {})

        self.assertIn("?key=***&q=test", mensagem)
        self.assertIn("Authorization: ***", mensagem)
        self.assertNotIn(chave, mensagem)
        self.assertNotIn(token, mensagem)

    def test_metadados_invalidos_nao_iniciam_upload(self):
        with self.assertRaisesRegex(ValueError, "máximo 100"):
            yt.fazer_upload_youtube(self.video, "t" * 101, "r")
        self.assertFalse(os.path.exists(self.estado))
        self.execute.assert_not_called()

    def test_em_andamento_nao_republica(self):
        with open(self.estado, "w", encoding="utf-8") as f:
            json.dump({"publicacoes": {self._hash("r"): {"status": "EM_ANDAMENTO"}}}, f)
        with self.assertRaises(RuntimeError) as ctx:
            yt.fazer_upload_youtube(self.video, "t", "r")
        self.assertIn("reconcili", str(ctx.exception))
        self.execute.assert_not_called()

    def test_falha_anterior_permite_nova_tentativa(self):
        with open(self.estado, "w", encoding="utf-8") as f:
            json.dump({"publicacoes": {self._hash("r"): {"status": "FALHA"}}}, f)
        self.execute.return_value = {"id": "novo", "status": {"privacyStatus": "public"}}
        resultado = yt.fazer_upload_youtube(self.video, "t", "r")
        self.assertEqual(resultado.video_id, "novo")

    def test_json_corrompido_erro_claro_sem_sobrescrever(self):
        with open(self.estado, "w", encoding="utf-8") as f:
            f.write("{quebrado")
        with self.assertRaises(RuntimeError):
            yt.fazer_upload_youtube(self.video, "t", "r")
        with open(self.estado, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{quebrado")
        self.execute.assert_not_called()

    def test_ja_publicado_retorna_id(self):
        with open(self.estado, "w", encoding="utf-8") as f:
            json.dump({"publicacoes": {self._hash("r"): {"status": "PUBLICADO", "video_id": "old"}}}, f)
        resultado = yt.fazer_upload_youtube(self.video, "t", "r")
        self.assertEqual((resultado.video_id, resultado.status, resultado.reutilizada), ("old", "PUBLICADO", True))
        self.execute.assert_not_called()

    def test_scheduled_grava_horario_utc_e_privacidade(self):
        publish_at = "2026-12-13T21:00:00Z"
        self.execute.return_value = {
            "id": "scheduled-id",
            "status": {"privacyStatus": "private", "publishAt": publish_at},
        }
        resultado = yt.fazer_upload_youtube(
            self.video, "t", "r", modo="scheduled", publish_at=publish_at
        )
        self.assertEqual((resultado.status, resultado.publish_at), ("AGENDADO", publish_at))
        self.assertEqual(
            self._estado()[self._hash("r")],
            {"status": "AGENDADO", "video_id": "scheduled-id", "publish_at": publish_at},
        )
        body = self.build.return_value.videos.return_value.insert.call_args.kwargs["body"]
        self.assertEqual(body["status"]["privacyStatus"], "private")
        self.assertEqual(body["status"]["publishAt"], publish_at)
        self.build.return_value.videos.return_value.update.assert_not_called()

    def test_private_grava_status_terminal_sem_publish_at(self):
        self.execute.return_value = {"id": "private-id", "status": {"privacyStatus": "private"}}
        resultado = yt.fazer_upload_youtube(self.video, "t", "r", modo="private")
        self.assertEqual(resultado.status, "PRIVADO")
        self.assertEqual(
            self._estado()[self._hash("r")],
            {"status": "PRIVADO", "video_id": "private-id"},
        )

    def test_privado_existente_bloqueia_novo_upload_por_hash(self):
        with open(self.estado, "w", encoding="utf-8") as f:
            json.dump(
                {"publicacoes": {self._hash("r"): {"status": "PRIVADO", "video_id": "private-id"}}},
                f,
            )
        resultado = yt.fazer_upload_youtube(self.video, "t", "r", modo="private")
        self.assertEqual(
            (resultado.status, resultado.video_id, resultado.reutilizada),
            ("PRIVADO", "private-id", True),
        )
        self.execute.assert_not_called()

    def test_projeto_nao_verificado_que_forca_privado_nao_marca_publicado(self):
        self.execute.return_value = {"id": "private-id", "status": {"privacyStatus": "private"}}
        resultado = yt.fazer_upload_youtube(self.video, "t", "r", modo="public")
        self.assertEqual(resultado.status, "PRIVADO")
        self.assertEqual(self._estado()[self._hash("r")]["status"], "PRIVADO")

    def test_api_sem_confirmar_publish_at_guarda_video_como_privado(self):
        publish_at = "2026-12-13T21:00:00Z"
        self.execute.return_value = {"id": "private-id", "status": {"privacyStatus": "private"}}
        resultado = yt.fazer_upload_youtube(
            self.video, "t", "r", modo="scheduled", publish_at=publish_at
        )
        self.assertEqual(resultado.status, "PRIVADO")
        self.assertNotIn("publish_at", self._estado()[self._hash("r")])

    def test_agendamento_existente_nao_reenvia_e_detecta_horario_divergente(self):
        publish_at = "2026-12-13T21:00:00Z"
        with open(self.estado, "w", encoding="utf-8") as f:
            json.dump(
                {"publicacoes": {self._hash("r"): {
                    "status": "AGENDADO", "video_id": "scheduled-id", "publish_at": publish_at,
                }}},
                f,
            )
        igual = yt.fazer_upload_youtube(
            self.video, "t", "r", modo="scheduled", publish_at=publish_at
        )
        divergente = yt.fazer_upload_youtube(
            self.video, "t", "r", modo="scheduled", publish_at="2026-12-14T21:00:00Z"
        )
        self.assertTrue(igual.reutilizada)
        self.assertFalse(igual.colisao_agendamento)
        self.assertTrue(divergente.reutilizada)
        self.assertTrue(divergente.colisao_agendamento)
        self.assertEqual(divergente.publish_at, publish_at)
        self.execute.assert_not_called()

    def test_calcular_publish_at_respeita_horario_e_antecedencia(self):
        agora = datetime(2026, 12, 12, 12, 0, tzinfo=yt.FUSO_PUBLICACAO)
        with mock.patch.dict(os.environ, {
            yt.HORARIO_PUBLICACAO_ENV: "18:00",
            yt.ANTECEDENCIA_PUBLICACAO_ENV: "24",
        }):
            self.assertEqual(yt.calcular_publish_at(agora), "2026-12-13T21:00:00Z")

    def test_modo_e_horario_invalidos_falham_explicitamente(self):
        with self.assertRaisesRegex(ValueError, "public, private ou scheduled"):
            yt.obter_modo_publicacao("unlisted")
        with mock.patch.dict(os.environ, {yt.HORARIO_PUBLICACAO_ENV: "25:61"}):
            with self.assertRaisesRegex(ValueError, "HH:MM"):
                yt.calcular_publish_at()

    def test_modo_padrao_agendado_e_public_exige_configuracao_explicita(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(yt.obter_modo_publicacao(), "scheduled")
        with mock.patch.dict(os.environ, {yt.MODO_PUBLICACAO_ENV: "public"}):
            self.assertEqual(yt.obter_modo_publicacao(), "public")


if __name__ == "__main__":
    unittest.main()
