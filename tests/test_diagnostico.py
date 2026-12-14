import json
import os
import tempfile
import unittest
from unittest import mock

import bot_main


class ClassificarErroTest(unittest.TestCase):
    def test_categorias(self):
        casos = [
            (RuntimeError("invalid_grant: Token expired"), "credencial"),
            (RuntimeError("HttpError 429 quotaExceeded"), "quota"),
            (TimeoutError("read timed out"), "rede"),
            (RuntimeError("ffmpeg falhou"), "render"),
            (ValueError("vídeo inválido"), "validacao"),
            (RuntimeError("roteiro vazio"), "conteudo"),
            (RuntimeError("xyz"), "desconhecido"),
        ]
        for err, esperado in casos:
            self.assertEqual(bot_main.classificar_erro(err), esperado, str(err))

    def test_usa_causa_encadeada(self):
        try:
            try:
                raise ConnectionError("connection reset")
            except ConnectionError as causa:
                raise RuntimeError("falhou") from causa
        except RuntimeError as err:
            self.assertEqual(bot_main.classificar_erro(err), "rede")


class RedigirTest(unittest.TestCase):
    def test_mascara_token_e_trunca(self):
        segredo = "ya29.A0" + "x" * 60
        saida = bot_main.redigir(f"erro com {segredo} fim")
        self.assertNotIn("x" * 24, saida)
        self.assertIn("[REDIGIDO]", saida)
        self.assertLessEqual(len(bot_main.redigir("a b " * 500)), bot_main.MAX_MENSAGEM + 3)


class ResumoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.resumo = os.path.join(self.tmp.name, "run_summary.json")
        self.step = os.path.join(self.tmp.name, "step.md")
        mm = mock.MagicMock()
        patches = [
            mock.patch.object(bot_main, "RUN_SUMMARY_PATH", self.resumo),
            mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": self.step}),
            mock.patch.object(bot_main, "gerar_roteiro_gemini", return_value=("T", "R")),
            mock.patch.object(bot_main, "gerar_audio_edge_tts", new=mock.AsyncMock(return_value=True)),
            mock.patch.object(bot_main, "_criar_media_manager", return_value=mm),
            mock.patch.object(bot_main, "escolher_fundo_e_criar_video", return_value="out.mp4"),
            mock.patch.object(bot_main, "validar_video_final", return_value=True),
            mock.patch.object(
                bot_main,
                "fazer_upload_youtube",
                return_value=mock.Mock(
                    video_id="id1",
                    status="PUBLICADO",
                    publish_at=None,
                    reutilizada=False,
                    colisao_agendamento=False,
                ),
            ),
            mock.patch.object(bot_main, "HISTORICO_PATH", os.path.join(self.tmp.name, "historico_roteiros.json")),
        ]
        for p in patches:
            p.start()
        self.addCleanup(mock.patch.stopall)

    def _ler(self):
        with open(self.resumo, encoding="utf-8") as f:
            return json.load(f)

    def test_sucesso(self):
        bot_main.main(dry_run=False)
        dados = self._ler()
        self.assertEqual(dados["resultado"], "sucesso")
        self.assertEqual([e["resultado"] for e in dados["etapas"]], ["ok"] * 4)
        with open(self.step, encoding="utf-8") as f:
            self.assertIn("| sucesso |", f.read())

    def test_falha_classificada_e_redigida(self):
        segredo = "A" * 40
        bot_main.fazer_upload_youtube.side_effect = RuntimeError(f"HTTP 429 quota key={segredo}")
        with self.assertRaises(SystemExit):
            bot_main.main(dry_run=False)
        dados = self._ler()
        falha = dados["etapas"][-1]
        self.assertEqual((dados["resultado"], falha["resultado"], falha["categoria"]), ("falha", "falha", "quota"))
        self.assertNotIn(segredo, json.dumps(dados))
        with open(self.step, encoding="utf-8") as f:
            self.assertIn("cota", f.read().lower())

    def test_sem_step_summary_nao_quebra(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("GITHUB_STEP_SUMMARY")
            bot_main.main(dry_run=True)
        self.assertEqual(self._ler()["resultado"], "dry-run")


if __name__ == "__main__":
    unittest.main()
