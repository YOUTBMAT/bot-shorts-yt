import json
import os
import tempfile
import unittest
from unittest import mock

import bot_main
from services import metricas


def resumo(resultado="sucesso", falha=None, **extra):
    etapas = [{"etapa": "G", "resultado": "ok", "duracao_s": 2.0}, {"etapa": "R", "resultado": "ok", "duracao_s": 10.0}]
    if falha:
        etapas = etapas[:1] + [{"etapa": falha, "resultado": "falha", "duracao_s": 1.0, "categoria": "render"}]
    return {"resultado": resultado, "dry_run": False, "duracao_total_s": 12.0, "etapas": etapas, **extra}


class MetricasTest(unittest.TestCase):
    def test_registro_sucesso_e_falha(self):
        ok = metricas.registro_de_resumo(resumo(fallback_midia=True))
        self.assertIsNone(ok["etapa_falha"])
        self.assertEqual(ok["duracoes_s"], {"G": 2.0, "R": 10.0})
        self.assertTrue(ok["fallback_midia"])
        ko = metricas.registro_de_resumo(resumo("falha", falha="R"))
        self.assertEqual((ko["etapa_falha"], ko["categoria"]), ("R", "render"))

    def test_acumular_limita_tamanho(self):
        dados = None
        for _ in range(5):
            dados = metricas.acumular(dados, metricas.registro_de_resumo(resumo()), maximo=3)
        self.assertEqual(len(dados["execucoes"]), 3)

    def test_agregados(self):
        dados = None
        for r in (resumo(fallback_midia=False), resumo(fallback_midia=True), resumo("falha", falha="R")):
            dados = metricas.acumular(dados, metricas.registro_de_resumo(r))
        dados = metricas.acumular(dados, metricas.registro_de_resumo({**resumo("dry-run"), "dry_run": True}))
        ag = metricas.agregados(dados)
        self.assertEqual(ag["execucoes"], 3)
        self.assertAlmostEqual(ag["taxa_sucesso"], 2 / 3)
        self.assertAlmostEqual(ag["taxa_sucesso_por_etapa"]["R"], 2 / 3)
        self.assertEqual(ag["taxa_sucesso_por_etapa"]["G"], 1.0)
        self.assertEqual(ag["tempo_medio_por_etapa_s"]["R"], 10.0)
        self.assertEqual(ag["taxa_fallback"], 0.5)

    def test_agregados_vazio(self):
        ag = metricas.agregados(None)
        self.assertIsNone(ag["taxa_sucesso"])
        self.assertIsNone(ag["taxa_fallback"])

    def test_registrar_execucao_grava_e_acumula(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = os.path.join(tmp, "metricas.json")
            metricas.registrar_execucao(resumo(), caminho)
            metricas.registrar_execucao(resumo(), caminho)
            with open(caminho, encoding="utf-8") as f:
                self.assertEqual(len(json.load(f)["execucoes"]), 2)
            self.assertFalse(os.path.exists(caminho + ".tmp"))

    def test_bot_main_nao_cai_se_metricas_falham(self):
        with mock.patch.object(bot_main, "registrar_execucao", side_effect=OSError("disco")):
            bot_main._registrar_metricas({"resultado": "sucesso", "etapas": []})  # não levanta


if __name__ == "__main__":
    unittest.main()
