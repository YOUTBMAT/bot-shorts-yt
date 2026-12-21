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

    def test_registro_guarda_qa_resumido_e_run_url_sem_credenciais(self):
        run_resumo = resumo(
            qa={
                "resultado": "reprovado",
                "erros": ["frames pretos: 1.2s"],
                "intervalos_pretos": [
                    {
                        "inicio_s": 2.0,
                        "fim_s": 3.2,
                        "duracao_s": 1.2,
                        "trechos_broll": [{"caminho": "nao deve ser gravado"}],
                    }
                ],
            },
            gh_run_url="https://github.com/acme/shorts/actions/runs/123",
        )

        registro = metricas.registro_de_resumo(run_resumo)

        self.assertEqual(registro["qa"]["resultado"], "reprovado")
        self.assertEqual(registro["qa"]["erros"], ["frames pretos: 1.2s"])
        self.assertEqual(registro["qa"]["intervalos_pretos"], [
            {"inicio_s": 2.0, "fim_s": 3.2, "duracao_s": 1.2}
        ])
        self.assertEqual(registro["gh_run_url"], run_resumo["gh_run_url"])
        self.assertIsNone(metricas.url_execucao_segura(
            "https://user:token@github.com/acme/shorts/actions/runs/123"
        ))
        self.assertNotIn("gh_run_url", metricas.registro_de_resumo({
            **run_resumo, "gh_run_url": "not a URL"
        }))

    def test_acumular_limita_tamanho(self):
        dados = None
        for _ in range(5):
            dados = metricas.acumular(dados, metricas.registro_de_resumo(resumo()), maximo=3)
        self.assertEqual(len(dados["execucoes"]), 3)

    def test_acumular_preserva_estatisticas_youtube(self):
        estatisticas = [{"video_id": "abc", "views": 10}]

        dados = metricas.acumular(
            {"estatisticas_youtube": estatisticas, "outra_secao": {"x": 1}},
            metricas.registro_de_resumo(resumo()),
        )

        self.assertEqual(dados["estatisticas_youtube"], estatisticas)
        self.assertEqual(dados["outra_secao"], {"x": 1})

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
