import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from google.auth.exceptions import RefreshError

from services import preflight_service as preflight


class PreflightServiceTest(unittest.TestCase):
    def test_token_ausente_ou_json_invalido(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(preflight._verificar_token_youtube(), (False, "YOUTUBE_TOKEN_JSON ausente."))
        with mock.patch.dict(os.environ, {"YOUTUBE_TOKEN_JSON": "{invalido"}):
            ok, detalhe = preflight._verificar_token_youtube()
        self.assertFalse(ok)
        self.assertIn("JSON valido", detalhe)

    def test_token_exige_apenas_escopo_upload(self):
        credenciais = mock.Mock(scopes=[preflight.YOUTUBE_UPLOAD_SCOPE, "https://www.googleapis.com/auth/youtube"])
        with mock.patch.dict(os.environ, {"YOUTUBE_TOKEN_JSON": "{}"}), mock.patch.object(
            preflight.Credentials, "from_authorized_user_info", return_value=credenciais
        ), mock.patch.object(credenciais, "refresh") as refresh:
            ok, detalhe = preflight._verificar_token_youtube()
        self.assertFalse(ok)
        self.assertIn("somente o escopo youtube.upload", detalhe)
        refresh.assert_not_called()

    def test_token_valido_faz_refresh_sem_expor_credenciais(self):
        credenciais = mock.Mock(scopes=[preflight.YOUTUBE_UPLOAD_SCOPE])
        with mock.patch.dict(os.environ, {"YOUTUBE_TOKEN_JSON": '{"refresh_token":"fake-token"}'}), mock.patch.object(
            preflight.Credentials, "from_authorized_user_info", return_value=credenciais
        ), mock.patch.object(preflight, "Request", return_value="request") as request:
            resultado = preflight._verificar_token_youtube()
        self.assertTrue(resultado[0])
        credenciais.refresh.assert_called_once_with("request")
        request.assert_called_once_with()

    def test_invalid_grant_gera_diagnostico_sem_mensagem_secreta(self):
        credenciais = mock.Mock(
            scopes=[preflight.YOUTUBE_UPLOAD_SCOPE],
            refresh=mock.Mock(side_effect=RefreshError("invalid_grant fake-token")),
        )
        with mock.patch.dict(os.environ, {"YOUTUBE_TOKEN_JSON": "{}"}), mock.patch.object(
            preflight.Credentials, "from_authorized_user_info", return_value=credenciais
        ):
            ok, detalhe = preflight._verificar_token_youtube()
        self.assertFalse(ok)
        self.assertIn("invalid_grant", detalhe)
        self.assertNotIn("fake-token", detalhe)

    def test_preflight_verifica_requisitos_e_informa_cota_manual(self):
        with tempfile.TemporaryDirectory() as pasta:
            fundo = os.path.join(pasta, "fundo.mp4")
            musica = os.path.join(pasta, "musica.mp3")
            with open(fundo, "wb") as arquivo:
                arquivo.write(b"video")
            with open(musica, "wb") as arquivo:
                arquivo.write(b"audio")
            saida = io.StringIO()
            with (
                mock.patch.dict(os.environ, {"GEMINI_API_KEY": "fake-key", "PEXELS_API_KEY": ""}),
                mock.patch.object(preflight, "VIDEO_FUNDO_PATH", fundo),
                mock.patch.object(preflight, "MUSICA_PATH", musica),
                mock.patch.object(preflight, "_verificar_token_youtube", return_value=(True, "válido")),
                mock.patch.object(preflight.shutil, "which", return_value="tool"),
                mock.patch.object(preflight.os.path, "isfile", return_value=True),
                mock.patch.object(preflight.shutil, "disk_usage", return_value=mock.Mock(free=2 * 1024**3)),
                redirect_stdout(saida),
            ):
                ok = preflight.verificar_preflight()
        self.assertTrue(ok)
        self.assertIn("Preflight concluido", saida.getvalue())
        self.assertIn("Cota YouTube: consulte", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
