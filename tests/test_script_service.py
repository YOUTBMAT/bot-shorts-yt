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
JSON_COM_ALEGACAO = json.dumps({
    "titulo": "Titulo bom palavra",
    "roteiro": ROTEIRO_OK,
    "alegacoes": [{
        "texto": "Alegação verificável.",
        "fonte": {"nome": "Fonte", "url": "https://example.com/fato"},
    }],
})
REVISAO_OK = '{"avaliacoes": [{"indice": 0, "veredito": "suportada"}]}'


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

    def test_formato_das_metricas_quando_nao_ha_revisao(self, sleep):
        self._run(_client(_resp(JSON_OK)))
        tentativa = ss.ultimas_tentativas()[0]
        self.assertEqual(
            set(tentativa["geracao"]),
            {"duracao_s", "tokens_entrada", "tokens_saida", "tokens_raciocinio"},
        )
        self.assertIsInstance(tentativa["geracao"]["duracao_s"], float)
        self.assertIsNone(tentativa["geracao"]["tokens_entrada"])
        self.assertIsNone(tentativa["geracao"]["tokens_saida"])
        self.assertIsNone(tentativa["geracao"]["tokens_raciocinio"])
        self.assertEqual(
            tentativa["revisao_factual"],
            {
                "duracao_s": None,
                "tokens_entrada": None,
                "tokens_saida": None,
                "tokens_raciocinio": None,
            },
        )
        self.assertEqual(tentativa["tentativas_revisao_factual"], 0)
        self.assertEqual(tentativa["chamadas_revisao_factual"], [])

    def test_metricas_separadas_e_tokens_de_cada_chamada(self, sleep):
        alegacoes = [{"texto": "Fato", "fonte_nome": "Fonte", "fonte_url": "https://example.com"}]
        geracao = _resp(JSON_OK)
        geracao.usage_metadata = SimpleNamespace(
            prompt_token_count=11,
            candidates_token_count=22,
            thoughts_token_count=33,
        )
        revisao = _resp('{"avaliacoes": []}')
        revisao.usage_metadata = SimpleNamespace(prompt_token_count=44)
        client = _client(geracao, revisao)
        with mock.patch.object(ss.editorial, "normalizar_alegacoes", return_value=alegacoes), \
             mock.patch.object(ss.editorial, "problemas_qualidade", return_value=[]), \
             mock.patch.object(ss.editorial, "problemas_novidade", return_value=[]), \
             mock.patch.object(ss.editorial, "alegacoes_reprovadas", return_value=[]), \
             mock.patch.object(ss.time, "perf_counter", side_effect=[0, 1, 1.25, 2, 2.5, 3]):
            self._run(client)
        tentativa = ss.ultimas_tentativas()[0]
        self.assertEqual(tentativa["duracao_s"], 3)
        self.assertEqual(
            tentativa["geracao"],
            {
                "duracao_s": 0.25,
                "tokens_entrada": 11,
                "tokens_saida": 22,
                "tokens_raciocinio": 33,
            },
        )
        self.assertEqual(
            tentativa["revisao_factual"],
            {
                "duracao_s": 0.5,
                "tokens_entrada": 44,
                "tokens_saida": None,
                "tokens_raciocinio": None,
            },
        )
        self.assertEqual(tentativa["tentativas_revisao_factual"], 1)
        self.assertEqual(
            tentativa["chamadas_revisao_factual"],
            [{
                "duracao_s": 0.5,
                "tokens_entrada": 44,
                "tokens_saida": None,
                "tokens_raciocinio": None,
            }],
        )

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
                    "geracao": {
                        "duracao_s": mock.ANY,
                        "tokens_entrada": None,
                        "tokens_saida": None,
                        "tokens_raciocinio": None,
                    },
                    "revisao_factual": {
                        "duracao_s": None,
                        "tokens_entrada": None,
                        "tokens_saida": None,
                        "tokens_raciocinio": None,
                    },
                    "tentativas_revisao_factual": 0,
                    "chamadas_revisao_factual": [],
                },
                {
                    "modelo": "m2",
                    "tentativa": 1,
                    "motivo": "ok",
                    "duracao_s": mock.ANY,
                    "geracao": {
                        "duracao_s": mock.ANY,
                        "tokens_entrada": None,
                        "tokens_saida": None,
                        "tokens_raciocinio": None,
                    },
                    "revisao_factual": {
                        "duracao_s": None,
                        "tokens_entrada": None,
                        "tokens_saida": None,
                        "tokens_raciocinio": None,
                    },
                    "tentativas_revisao_factual": 0,
                    "chamadas_revisao_factual": [],
                },
            ],
        )
        sleep.assert_not_called()

    def test_registra_duracao_de_cada_tentativa(self, sleep):
        c = _client(_resp("nao e json"), _resp(JSON_OK))
        with mock.patch.object(
            ss.time,
            "perf_counter",
            side_effect=[10.0, 10.1, 10.2, 12.5, 20.0, 20.1, 20.2, 21.25],
        ):
            self.assertEqual(self._run(c)[0], "Titulo bom palavra")
        self.assertEqual(
            [tentativa["duracao_s"] for tentativa in ss.ultimas_tentativas()],
            [2.5, 1.25],
        )
        self.assertEqual(
            [tentativa["geracao"]["duracao_s"] for tentativa in ss.ultimas_tentativas()],
            [0.1, 0.1],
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

    def test_revisao_503_tenta_novamente_sem_regerar_o_roteiro(self, sleep):
        c = _client(_resp(JSON_COM_ALEGACAO), _api(503), _resp(REVISAO_OK))
        self.assertEqual(self._run(c)[0], "Titulo bom palavra")
        self.assertEqual(self._modelos_usados(c), ["m1", "m1", "m1"])
        self.assertEqual(c.models.generate_content.call_count, 3)
        sleep.assert_called_once_with(ss.GEMINI_503_RETRY_DELAY)
        tentativa = ss.ultimas_tentativas()[0]
        self.assertEqual(tentativa["tentativas_revisao_factual"], 2)
        self.assertEqual(len(tentativa["chamadas_revisao_factual"]), 2)

    def test_timeout_na_revisao_usa_backoff_e_nao_regera_o_roteiro(self, sleep):
        c = _client(
            _resp(JSON_COM_ALEGACAO),
            TimeoutError("timeout"),
            _resp(REVISAO_OK),
        )
        with mock.patch.object(ss.random, "uniform", return_value=0):
            self.assertEqual(self._run(c)[0], "Titulo bom palavra")
        self.assertEqual(c.models.generate_content.call_count, 3)
        sleep.assert_called_once_with(ss.RETRY_BACKOFF_BASE)
        self.assertEqual(ss.ultimas_tentativas()[0]["tentativas_revisao_factual"], 2)

    def test_revisao_429_persistente_registra_tres_chamadas_e_falha(self, sleep):
        c = _client(
            _resp(JSON_COM_ALEGACAO),
            _quota_api(),
            _quota_api(),
            _quota_api(),
        )
        with mock.patch.dict(os.environ, {"GEMINI_MODELS": "m1"}):
            with mock.patch.object(ss.random, "uniform", return_value=0):
                with self.assertRaises(RuntimeError):
                    self._run(c)
        self.assertEqual(c.models.generate_content.call_count, 4)
        sleep.assert_has_calls([mock.call(1.0), mock.call(2.0)])
        tentativa = ss.ultimas_tentativas()[0]
        self.assertEqual(tentativa["motivo"], "api_transitorio")
        self.assertEqual(tentativa["tentativas_revisao_factual"], 3)
        self.assertEqual(len(tentativa["chamadas_revisao_factual"]), 3)

    def test_geracao_invalida_nao_inicia_revisao(self, sleep):
        c = _client(_resp("nao e json"), _resp(JSON_OK))
        self.assertEqual(self._run(c)[0], "Titulo bom palavra")
        self.assertEqual(c.models.generate_content.call_count, 2)
        self.assertEqual(
            [t["tentativas_revisao_factual"] for t in ss.ultimas_tentativas()],
            [0, 0],
        )
        self.assertEqual(
            [t["chamadas_revisao_factual"] for t in ss.ultimas_tentativas()],
            [[], []],
        )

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

    def test_flag_scene_queries_fica_desligada_sem_env(self):
        with mock.patch.dict(os.environ, {ss.SCENE_QUERIES_ENV_VAR: ""}):
            self.assertFalse(ss.consultas_visuais_por_cena_ativas())

    def test_consultas_invalidas_sao_normalizadas_como_ausentes(self):
        self.assertEqual(ss._normalizar_consultas_visuais(None), [])
        self.assertEqual(ss._normalizar_consultas_visuais(["one"]), [])
        self.assertEqual(ss._normalizar_consultas_visuais(["one", ""]), [])
        self.assertEqual(ss._normalizar_consultas_visuais(["one", 2]), [])
        self.assertEqual(ss._normalizar_consultas_visuais(["  one  ", " two "]), ["one", "two"])

    def test_roteiro_por_cena_valida_estrutura_e_normaliza_queries_por_cena(self):
        palavras = ROTEIRO_OK.split()
        dados = {
            "titulo": "Titulo bom palavra",
            "cenas": [
                {"narracao": " ".join(palavras[:20])},
                {"narracao": " ".join(palavras[20:40]), "consultas_visuais_en": [" ", "ocean"]},
                {
                    "narracao": " ".join(palavras[40:]),
                    "consultas_visuais_en": ["moon surface", "night sky"],
                },
            ],
        }
        titulo, roteiro, cenas = ss._validar_roteiro_por_cena(dados)
        self.assertEqual(titulo, "Titulo bom palavra")
        self.assertEqual(roteiro, ROTEIRO_OK)
        self.assertEqual(cenas[0]["consultas_visuais_en"], [])
        self.assertEqual(cenas[1]["consultas_visuais_en"], [])
        self.assertEqual(cenas[2]["consultas_visuais_en"], ["moon surface", "night sky"])

    def test_roteiro_por_cena_rejeita_cena_sem_narracao(self):
        with self.assertRaisesRegex(ValueError, "sem narração"):
            ss._validar_roteiro_por_cena({
                "titulo": "Titulo",
                "cenas": [{"narracao": " "}],
            })


@mock.patch.dict(
    os.environ,
    {
        "GEMINI_API_KEY": "k",
        "GEMINI_MODELS": "m1,m2",
        ss.SCENE_QUERIES_ENV_VAR: "true",
    },
)
@mock.patch.object(ss.time, "sleep")
class GerarRoteiroPorCenaTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for nome, arq in (("HISTORICO_PATH", "h.json"), ("META_PATH", "m.json")):
            p = mock.patch.object(ss, nome, os.path.join(d.name, arq))
            p.start()
            self.addCleanup(p.stop)

    def test_response_schema_e_consultas_invalidas_nao_repetem_geracao(self, sleep):
        palavras = ROTEIRO_OK.split()
        cenas = [
            {"narracao": " ".join(palavras[:20])},
            {"narracao": " ".join(palavras[20:40]), "consultas_visuais_en": ["invalid"]},
            {
                "narracao": " ".join(palavras[40:]),
                "consultas_visuais_en": ["moon surface", "night sky"],
            },
        ]
        resposta = json.dumps({
            "titulo": "Titulo bom palavra",
            "cenas": cenas,
            "alegacoes": [],
        })
        client = _client(_resp(resposta))
        with mock.patch.object(ss.genai, "Client", return_value=client):
            self.assertEqual(ss.gerar_roteiro_gemini(), ("Titulo bom palavra", ROTEIRO_OK))

        config = client.models.generate_content.call_args.kwargs["config"].model_dump()
        self.assertEqual(config["response_mime_type"], "application/json")
        schema = config["response_schema"]
        self.assertEqual(schema["required"], ["titulo", "cenas", "alegacoes"])
        cena_schema = schema["properties"]["cenas"]["items"]
        self.assertEqual(cena_schema["required"], ["narracao"])
        consulta_schema = cena_schema["properties"]["consultas_visuais_en"]
        self.assertEqual((consulta_schema["minItems"], consulta_schema["maxItems"]), (2, 2))
        self.assertEqual(client.models.generate_content.call_count, 1)
        self.assertEqual(
            [cena["consultas_visuais_en"] for cena in ss.ultimas_cenas()],
            [[], [], ["moon surface", "night sky"]],
        )
        self.assertEqual(ss.ultimas_tentativas()[0]["motivo"], "ok")
        sleep.assert_not_called()

    def test_sem_cenas_rejeita_estrutura_e_reexecuta_geracao(self, sleep):
        palavras = ROTEIRO_OK.split()
        resposta = _resp(json.dumps({
            "titulo": "Titulo bom palavra",
            "cenas": [],
            "alegacoes": [],
        }))
        resposta_valida = _resp(json.dumps({
            "titulo": "Titulo bom palavra",
            "cenas": [
                {"narracao": " ".join(palavras[:20])},
                {"narracao": " ".join(palavras[20:40])},
                {"narracao": " ".join(palavras[40:])},
            ],
            "alegacoes": [],
        }))
        client = _client(resposta, resposta_valida)
        with mock.patch.object(ss.genai, "Client", return_value=client):
            self.assertEqual(ss.gerar_roteiro_gemini(), ("Titulo bom palavra", ROTEIRO_OK))
        self.assertEqual(client.models.generate_content.call_count, 2)


if __name__ == "__main__":
    unittest.main()
