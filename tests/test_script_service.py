import os
import unittest
from types import SimpleNamespace
from unittest import mock

from google.genai import errors

from services import script_service as ss

ROTEIRO_OK = " ".join(["palavra"] * 70)
JSON_OK = '{"titulo": "Titulo bom", "roteiro": "%s"}' % ROTEIRO_OK


def _client(*efeitos):
    client = mock.Mock()
    client.models.generate_content.side_effect = list(efeitos)
    return client


def _resp(texto):
    return SimpleNamespace(text=texto)


def _api(codigo):
    return errors.APIError(codigo, {"error": {"message": "x"}})


@mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "GEMINI_MODELS": "m1,m2"})
@mock.patch.object(ss.time, "sleep")
class GerarRoteiroTest(unittest.TestCase):
    def _run(self, client):
        with mock.patch.object(ss.genai, "Client", return_value=client):
            return ss.gerar_roteiro_gemini()

    def _modelos_usados(self, client):
        return [c.kwargs["model"] for c in client.models.generate_content.call_args_list]

    def test_sucesso(self, sleep):
        c = _client(_resp(JSON_OK))
        self.assertEqual(self._run(c), ("Titulo bom", ROTEIRO_OK))
        sleep.assert_not_called()

    def test_503_esgota_modelo_e_cai_no_fallback(self, sleep):
        c = _client(_api(503), _api(503), _api(503), _resp(JSON_OK))
        self.assertEqual(self._run(c)[0], "Titulo bom")
        self.assertEqual(self._modelos_usados(c), ["m1", "m1", "m1", "m2"])
        self.assertEqual(sleep.call_count, 2)

    def test_401_permanente_falha_sem_retry(self, sleep):
        c = _client(_api(401))
        with self.assertRaises(ss.RoteiroPermanenteError) as cm:
            self._run(c)
        self.assertIn("GEMINI_API_KEY", str(cm.exception))
        self.assertEqual(c.models.generate_content.call_count, 1)
        sleep.assert_not_called()

    def test_404_pula_para_proximo_modelo(self, sleep):
        c = _client(_api(404), _resp(JSON_OK))
        self._run(c)
        self.assertEqual(self._modelos_usados(c), ["m1", "m2"])
        sleep.assert_not_called()

    def test_roteiro_invalido_tenta_de_novo(self, sleep):
        c = _client(_resp('{"titulo": "t", "roteiro": "curto"}'), _resp(JSON_OK))
        self.assertEqual(self._run(c)[0], "Titulo bom")

    def test_tudo_invalido_levanta_erro(self, sleep):
        c = _client(*[_resp("nao e json")] * 6)
        with self.assertRaises(RuntimeError):
            self._run(c)
        self.assertEqual(c.models.generate_content.call_count, 6)

    def test_sem_api_key(self, sleep):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            with self.assertRaises(ss.RoteiroPermanenteError):
                ss.gerar_roteiro_gemini()


class ValidacaoTest(unittest.TestCase):
    def test_chaves_ausentes(self):
        with self.assertRaises(ValueError):
            ss._validar_roteiro({"titulo": "x"})

    def test_titulo_longo_truncado(self):
        t, _ = ss._validar_roteiro({"titulo": "a" * 200, "roteiro": ROTEIRO_OK})
        self.assertLessEqual(len(t), ss.TITULO_MAX_CARACTERES)

    def test_modelos_padrao_e_env(self):
        with mock.patch.dict(os.environ, {"GEMINI_MODELS": ""}):
            self.assertEqual(ss._modelos(), ss.DEFAULT_MODELS)
        with mock.patch.dict(os.environ, {"GEMINI_MODELS": " a , b ,"}):
            self.assertEqual(ss._modelos(), ["a", "b"])


if __name__ == "__main__":
    unittest.main()
