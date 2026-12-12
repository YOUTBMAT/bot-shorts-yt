import io
import os
import unittest
from contextlib import redirect_stdout
from unittest import mock

import bot_main


class BotMainTest(unittest.TestCase):
    def setUp(self):
        self.mm = mock.MagicMock()
        patches = {
            "gerar_roteiro_gemini": mock.patch.object(bot_main, "gerar_roteiro_gemini", return_value=("Tit", "Rot")),
            "gerar_audio_edge_tts": mock.patch.object(bot_main, "gerar_audio_edge_tts", new=mock.AsyncMock(return_value=True)),
            "_criar_media_manager": mock.patch.object(bot_main, "_criar_media_manager", return_value=self.mm),
            "escolher_fundo_e_criar_video": mock.patch.object(bot_main, "escolher_fundo_e_criar_video", return_value="out.mp4"),
            "validar_video_final": mock.patch.object(bot_main, "validar_video_final", return_value=True),
            "registrar_historico": mock.patch.object(bot_main, "registrar_historico"),
            "fazer_upload_youtube": mock.patch.object(bot_main, "fazer_upload_youtube", return_value="id1"),
            "registrar_execucao": mock.patch.object(bot_main, "registrar_execucao"),
            "notificar_resultado": mock.patch.object(bot_main, "notificar_resultado"),
        }
        self.m = {k: p.start() for k, p in patches.items()}
        self.addCleanup(mock.patch.stopall)

    def _run(self, **kw):
        buf = io.StringIO()
        with redirect_stdout(buf):
            try:
                bot_main.main(**kw)
            finally:
                self.out = buf.getvalue()

    def test_padrao_faz_upload(self):
        with mock.patch.dict(os.environ, {"DRY_RUN": ""}):
            self._run()
        self.m["fazer_upload_youtube"].assert_called_once()
        resumo, titulo, video_id = self.m["notificar_resultado"].call_args.args
        self.assertEqual((resumo["resultado"], titulo, video_id), ("sucesso", "Tit", "id1"))

    def test_historico_so_apos_upload_ok(self):
        self._run(dry_run=False)
        self.m["registrar_historico"].assert_called_once_with(bot_main.HISTORICO_PATH, "Tit", "Rot")

    def test_dry_run_nao_grava_historico(self):
        self._run(dry_run=True)
        self.m["registrar_historico"].assert_not_called()
        self.m["notificar_resultado"].assert_not_called()

    def test_upload_falho_nao_grava_historico(self):
        self.m["fazer_upload_youtube"].side_effect = RuntimeError("x")
        with self.assertRaises(SystemExit):
            self._run(dry_run=False)
        self.m["registrar_historico"].assert_not_called()
        resumo, titulo, video_id = self.m["notificar_resultado"].call_args.args
        self.assertEqual(resumo["resultado"], "falha")
        self.assertEqual(titulo, "Tit")
        self.assertIsNone(video_id)

    def test_falha_ao_gravar_historico_nao_derruba(self):
        self.m["registrar_historico"].side_effect = OSError("disco")
        self._run(dry_run=False)
        self.assertIn("histórico não foi gravado", self.out)

    def test_dry_run_flag_nao_faz_upload_e_loga(self):
        self._run(dry_run=True)
        self.m["fazer_upload_youtube"].assert_not_called()
        self.assertIn("DRY-RUN", self.out)
        self.assertIn("out.mp4", self.out)
        self.assertIn("Tit", self.out)

    def test_dry_run_env(self):
        with mock.patch.dict(os.environ, {"DRY_RUN": "1"}):
            self._run()
        self.m["fazer_upload_youtube"].assert_not_called()

    def test_erro_de_etapa_sai_com_codigo_1(self):
        self.m["gerar_roteiro_gemini"].side_effect = ValueError("boom")
        with self.assertRaises(SystemExit) as ctx:
            self._run(dry_run=False)
        self.assertEqual(ctx.exception.code, 1)
        self.assertIn("Gemini", self.out)

    def test_video_invalido_sai_com_1_sem_upload(self):
        self.m["validar_video_final"].return_value = False
        with self.assertRaises(SystemExit) as ctx:
            self._run(dry_run=False)
        self.assertEqual(ctx.exception.code, 1)
        self.m["fazer_upload_youtube"].assert_not_called()


if __name__ == "__main__":
    unittest.main()
