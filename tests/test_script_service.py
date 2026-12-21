import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from google.genai import errors

from services import script_service as ss

ROTEIRO_OK = " ".join(["Palavra boa para o titulo bom e mais algumas outras."] * 7)
JSON_OK = json.dumps({"titulo": "Titulo bom palavra", "roteiro": ROTEIRO_OK, "alegacoes": []})


def _client(*efeitos):
    client = mock.Mock()
    client.models.generate_content.side_effect = list(efeitos)
    return client


def _resp(texto):
    return SimpleNamespace(text=texto)


def _api(codigo):
    return errors.APIError(codigo, {"error": {"message": "x"}})


def _quota_api():
    return errors.APIError(
        429,
        {"error": {"message": "quota exhausted", "status": "RESOURCE_EXHAUSTED"}},
    )


@mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "GEMINI_MODELS": "m1,m2"})
@mock.patch.object(ss.time, "sleep")
class GerarRoteiroTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for nome, arq in (("HISTORICO_PATH", "h.json"), ("META_PATH", "m.json")):
            p = mock.patch.object(ss, nome, os.path.join(d.name, arq))
            p.start()
            self.addCleanup(p.stop)

    def _run(self, client):
        with mock.patch.object(ss.genai, "Client", return_value=client) as factory:
            result = ss.gerar_roteiro_gemini()
        self.client_factory = factory
        return result

    def _modelos_usados(self, client):
        return [c.kwargs["model"] for c in client.models.generate_content.call_args_list]

    def test_sucesso(self, sleep):
        c = _client(_resp(JSON_OK))
        self.assertEqual(self._run(c), ("Titulo bom palavra", ROTEIRO_OK))
        sleep.assert_not_called()
        options = self.client_factory.call_args.kwargs["http_options"]
        self.assertEqual(options.retry_options.attempts, 1)

    def test_429_cota_pula_direto_para_o_proximo_modelo(self, sleep):
        c = _client(_quota_api(), _resp(JSON_OK))
        self.assertEqual(self._run(c)[0], "Titulo bom palavra")
        self.assertEqual(self._modelos_usados(c), ["m1", "m2"])
        self.assertEqual(
            ss.ultimas_tentativas(),
            [
                {
                    "modelo": "m1",
                    "tentativa": 1,
                    "motivo": "api_transitorio",
                    "duracao_s": mock.ANY,
                },
                {
                    "modelo": "m2",
                    "tentativa": 1,
                    "motivo": "ok",
                    "duracao_s": mock.ANY,
                },
            ],
        )
        sleep.assert_not_called()

    def test_registra_duracao_de_cada_tentativa(self, sleep):
        c = _client(_resp("nao e json"), _resp(JSON_OK))
        with mock.patch.object(ss.time, "perf_counter", side_effect=[10.0, 12.5, 20.0, 21.25]):
            self.assertEqual(self._run(c)[0], "Titulo bom palavra")
        self.assertEqual(
            [tentativa["duracao_s"] for tentativa in ss.ultimas_tentativas()],
            [2.5, 1.25],
        )

    def test_503_faz_uma_retentativa_apos_cinco_segundos(self, sleep):
        c = _client(_api(503), _resp(JSON_OK))
        self.assertEqual(self._run(c)[0], "Titulo bom palavra")
        self.assertEqual(self._modelos_usados(c), ["m1", "m1"])
        sleep.assert_called_once_with(5.0)

    def test_503_persistente_avanca_ao_proximo_modelo(self, sleep):
        c = _client(_api(503), _api(503), _resp(JSON_OK))
        self.assertEqual(self._run(c)[0], "Titulo bom palavra")
        self.assertEqual(self._modelos_usados(c), ["m1", "m1", "m2"])
        sleep.assert_called_once_with(5.0)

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
        self.assertEqual(self._run(c)[0], "Titulo bom palavra")

    def test_sem_chave_alegacoes_e_rejeitado(self, sleep):
        sem = json.dumps({"titulo": "Titulo bom palavra", "roteiro": ROTEIRO_OK})
        c = _client(_resp(sem), _resp(JSON_OK))
        self._run(c)
        self.assertEqual(c.models.generate_content.call_count, 2)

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
            self.assertEqual(
                ss._modelos(),
                ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite"],
            )
        with mock.patch.dict(os.environ, {"GEMINI_MODELS": " a , b ,"}):
            self.assertEqual(ss._modelos(), ["a", "b"])

    def test_prompt_inclui_apenas_os_30_temas_mais_recentes(self):
        historico = [{"titulo": f"Tema {indice}"} for indice in range(35)]
        prompt = ss._montar_prompt_roteiro(historico)
        self.assertIn("- Tema 34", prompt)
        self.assertIn("- Tema 5", prompt)
        self.assertNotIn("- Tema 4", prompt)


if __name__ == "__main__":
    unittest.main()
