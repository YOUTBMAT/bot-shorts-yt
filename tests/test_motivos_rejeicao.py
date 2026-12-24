import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import bot_main
from google.genai import errors
from services import script_service as ss

ROTEIRO_OK = " ".join(["Palavra boa para o titulo bom e mais algumas outras."] * 7)
JSON_OK = json.dumps({"titulo": "Titulo bom palavra", "roteiro": ROTEIRO_OK, "alegacoes": []})


def _resp(texto):
    return SimpleNamespace(text=texto)


class MotivoCurtoTest(unittest.TestCase):
    def test_categorias(self):
        casos = {
            "Reprovado na revisão: alegação duvidosa: x": "fonte_ausente",
            "Alegação 0 sem fonte (nome + URL)": "fonte_ausente",
            "Reprovado editorialmente: similaridade 0.9 >= 0.8": "similar_historico",
            "Roteiro fora do tamanho esperado (3 palavras).": "duracao",
            "Reprovado editorialmente: título sem nenhuma palavra-chave": "titulo",
            "JSON não contém as chaves": "formato",
        }
        for msg, esperado in casos.items():
            self.assertEqual(ss._motivo_curto(ValueError(msg)), esperado, msg)

    def test_api_e_sem_segredo(self):
        err = errors.APIError(503, {"error": {"message": "key=SEGREDO"}})
        self.assertEqual(ss._motivo_curto(err), "api_transitorio")


@mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "GEMINI_MODELS": "m1"})
@mock.patch.object(ss.time, "sleep")
class RegistroTest(unittest.TestCase):
    def test_registra_por_tentativa_sem_mudar_retorno(self, _sleep):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for nome, arq in (("HISTORICO_PATH", "h.json"), ("META_PATH", "m.json")):
            p = mock.patch.object(ss, nome, os.path.join(d.name, arq))
            p.start()
            self.addCleanup(p.stop)
        client = mock.Mock()
        client.models.generate_content.side_effect = [_resp("lixo"), _resp(JSON_OK)]
        with mock.patch.object(ss.genai, "Client", return_value=client):
            self.assertEqual(ss.gerar_roteiro_gemini(), ("Titulo bom palavra", ROTEIRO_OK))
        tentativas = ss.ultimas_tentativas()
        self.assertEqual(
            [(t["modelo"], t["tentativa"], t["motivo"]) for t in tentativas],
            [("m1", 1, "formato"), ("m1", 2, "ok")],
        )
        self.assertTrue(all(isinstance(t["duracao_s"], float) for t in tentativas))


class ResumoTest(unittest.TestCase):
    def test_resumo_e_tabela(self):
        tent = [
            {"modelo": "m", "tentativa": 1, "motivo": "duracao", "duracao_s": 1.25},
            {"modelo": "m", "tentativa": 2, "motivo": "ok", "duracao_s": 2.5},
        ]
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        passo = os.path.join(d.name, "step.md")
        with mock.patch.object(bot_main, "ultimas_tentativas", return_value=tent), \
             mock.patch.object(bot_main, "RUN_SUMMARY_PATH", os.path.join(d.name, "r.json")), \
             mock.patch.dict(os.environ, {
                 "GITHUB_STEP_SUMMARY": passo,
                 "SHORTS_SCENE_QUERIES": "true",
             }):
            resumo = bot_main._gravar_resumo(
                "sucesso",
                True,
                1.0,
                pexels_fallback_landscape_buscas=2,
                pexels_scene_query_searches=3,
                pexels_dictionary_fallback_searches=4,
            )
        self.assertEqual(resumo["tentativas_roteiro"], tent)
        self.assertEqual(resumo["pexels_fallback_landscape_buscas"], 2)
        self.assertTrue(resumo["scene_queries_enabled"])
        self.assertEqual(resumo["pexels_scene_query_searches"], 3)
        self.assertEqual(resumo["pexels_dictionary_fallback_searches"], 4)
        with open(os.path.join(d.name, "r.json"), encoding="utf-8") as f:
            salvo = json.load(f)
            self.assertEqual(salvo["tentativas_roteiro"], tent)
            self.assertEqual(salvo["pexels_fallback_landscape_buscas"], 2)
            self.assertTrue(salvo["scene_queries_enabled"])
            self.assertEqual(salvo["pexels_scene_query_searches"], 3)
            self.assertEqual(salvo["pexels_dictionary_fallback_searches"], 4)
        with open(passo, encoding="utf-8") as f:
            conteudo = f.read()
            self.assertIn("| duracao | 1 |", conteudo)
            self.assertIn("Buscas Pexels com fallback landscape: 2", conteudo)
            self.assertIn("Consultas Pexels por cena: 3", conteudo)
            self.assertIn("Consultas Pexels pelo dicionário fallback: 4", conteudo)
            self.assertIn("SHORTS_SCENE_QUERIES: on", conteudo)


if __name__ == "__main__":
    unittest.main()
