import json
import os
import tempfile
import unittest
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
            mock.patch.dict(os.environ, {"YOUTUBE_TOKEN_JSON": json.dumps({"token": "SEGREDO123"})}),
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
            return {"id": "abc"}
        self.execute.side_effect = execute
        self.assertEqual(yt.fazer_upload_youtube(self.video, "t", "r"), "abc")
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
        self.execute.return_value = {"id": "novo"}
        self.assertEqual(yt.fazer_upload_youtube(self.video, "t", "r"), "novo")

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
        self.assertEqual(yt.fazer_upload_youtube(self.video, "t", "r"), "old")
        self.execute.assert_not_called()


if __name__ == "__main__":
    unittest.main()
