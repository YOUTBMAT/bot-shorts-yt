import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

import bot_main
from services.media.constantes import VERSAO_ARQUIVOS_ESTADO
from tests._helpers import FakeMediaProvider, media_service


class BotMainTest(unittest.TestCase):
    def setUp(self):
        self.mm = mock.MagicMock()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.upload_result = mock.Mock(
            video_id="id1",
            status="PUBLICADO",
            publish_at=None,
            reutilizada=False,
            colisao_agendamento=False,
        )
        patches = {
            "gerar_roteiro_gemini": mock.patch.object(bot_main, "gerar_roteiro_gemini", return_value=("Tit", "Rot")),
            "gerar_audio_edge_tts": mock.patch.object(bot_main, "gerar_audio_edge_tts", new=mock.AsyncMock(return_value=True)),
            "_criar_media_manager": mock.patch.object(bot_main, "_criar_media_manager", return_value=self.mm),
            "escolher_fundo_e_criar_video": mock.patch.object(bot_main, "escolher_fundo_e_criar_video", return_value="out.mp4"),
            "validar_video_final": mock.patch.object(bot_main, "validar_video_final", return_value=True),
            "registrar_historico": mock.patch.object(bot_main, "registrar_historico"),
            "ultimas_cenas": mock.patch.object(bot_main, "ultimas_cenas", return_value=[]),
            "fazer_upload_youtube": mock.patch.object(
                bot_main, "fazer_upload_youtube", return_value=self.upload_result
            ),
            "criar_plano_publicacao": mock.patch.object(
                bot_main,
                "criar_plano_publicacao",
                return_value={"modo": "public", "publish_at": None, "body": {"status": {"privacyStatus": "public"}}},
            ),
            "registrar_execucao": mock.patch.object(bot_main, "registrar_execucao"),
            "coletar_estatisticas_publicas": mock.patch.object(bot_main, "coletar_estatisticas_publicas"),
            "notificar_resultado": mock.patch.object(bot_main, "notificar_resultado"),
            "run_summary_path": mock.patch.object(
                bot_main, "RUN_SUMMARY_PATH", os.path.join(self.tmp.name, "run_summary.json")
            ),
        }
        self.m = {k: p.start() for k, p in patches.items()}
        env_patch = mock.patch.dict(
            os.environ,
            {"SHORTS_PUBLICATION_MODE": "public", "SHORTS_SCENE_QUERIES": ""},
        )
        env_patch.start()
        self.addCleanup(env_patch.stop)
        self.addCleanup(mock.patch.stopall)

    def _run(self, **kw):
        buf = io.StringIO()
        with redirect_stdout(buf):
            try:
                bot_main.main(**kw)
            finally:
                self.out = buf.getvalue()

    def _rodar_com_historico_de_midia(self, dry_run, qa_aprovado):
        caminho_historico = os.path.join(self.tmp.name, "media_history.json")
        conteudo_inicial = {
            "versao": VERSAO_ARQUIVOS_ESTADO,
            "itens": ["anterior.mp4"],
            "fallbacks": [],
        }
        with open(caminho_historico, "w", encoding="utf-8") as arquivo:
            json.dump(conteudo_inicial, arquivo)
        with open(caminho_historico, "rb") as arquivo:
            bytes_iniciais = arquivo.read()

        manager = media_service.MediaManager(
            provider=FakeMediaProvider(), arquivo_historico=caminho_historico
        )
        self.m["_criar_media_manager"].return_value = manager

        def render(*_args, **_kwargs):
            manager._fallbacks.append({
                "trecho": "trecho sem candidato contextual",
                "motivo": "sem candidato relevante",
                "em": 1,
            })
            manager.registrar_usos_pendentes(["broll.mp4"])
            return "out.mp4"

        self.m["escolher_fundo_e_criar_video"].side_effect = render
        self.m["validar_video_final"].return_value = qa_aprovado
        try:
            self._run(dry_run=dry_run)
        except SystemExit:
            if qa_aprovado:
                raise

        return caminho_historico, bytes_iniciais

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
        self.m["coletar_estatisticas_publicas"].assert_not_called()

    def test_falha_na_coleta_nao_interrompe_publicacao(self):
        self.m["coletar_estatisticas_publicas"].side_effect = OSError("rede indisponível")

        self._run(dry_run=False)

        self.assertIn("Não foi possível coletar estatísticas do YouTube", self.out)
        self.m["notificar_resultado"].assert_called_once()

    def test_resumo_qa_usa_intervalos_e_erros_sem_caminhos_de_clipe(self):
        caminho_video = os.path.join(self.tmp.name, "video.mp4")
        pasta_qa = os.path.join(self.tmp.name, "qa")
        os.makedirs(pasta_qa)
        with open(os.path.join(pasta_qa, "qa_report.json"), "w", encoding="utf-8") as arquivo:
            json.dump({
                "erros": ["frames pretos: 1.0s"],
                "intervalos_frames_pretos": [{
                    "inicio_s": 2.0,
                    "fim_s": 3.0,
                    "duracao_s": 1.0,
                    "trechos_broll": [{"caminho": "cache/private.mp4"}],
                }],
            }, arquivo)

        qa_resumo = bot_main._resumo_qa(caminho_video, aprovado=False)

        self.assertEqual(qa_resumo["resultado"], "reprovado")
        self.assertEqual(qa_resumo["erros"], ["frames pretos: 1.0s"])
        self.assertEqual(qa_resumo["intervalos_pretos"], [
            {"inicio_s": 2.0, "fim_s": 3.0, "duracao_s": 1.0}
        ])

    def test_dry_run_nao_altera_historico_de_midia(self):
        caminho, bytes_iniciais = self._rodar_com_historico_de_midia(dry_run=True, qa_aprovado=True)
        with open(caminho, "rb") as arquivo:
            self.assertEqual(arquivo.read(), bytes_iniciais)

    def test_qa_reprovado_nao_altera_historico_de_midia(self):
        caminho, bytes_iniciais = self._rodar_com_historico_de_midia(dry_run=False, qa_aprovado=False)
        with open(caminho, "rb") as arquivo:
            self.assertEqual(arquivo.read(), bytes_iniciais)
        self.m["fazer_upload_youtube"].assert_not_called()

    def test_run_real_com_qa_aprovado_grava_historico_de_midia(self):
        caminho, _ = self._rodar_com_historico_de_midia(dry_run=False, qa_aprovado=True)
        with open(caminho, encoding="utf-8") as arquivo:
            historico = json.load(arquivo)
        self.assertEqual(historico["itens"][-1], "broll.mp4")
        self.assertEqual(historico["fallbacks"][-1]["trecho"], "trecho sem candidato contextual")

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

    def test_flag_encaminha_cenas_ao_render(self):
        cenas = [{
            "narracao": "Uma cena curta.",
            "consultas_visuais_en": ["short scene", "close-up"],
        }]
        self.m["ultimas_cenas"].return_value = cenas

        with mock.patch.dict(os.environ, {"SHORTS_SCENE_QUERIES": "1"}):
            self._run(dry_run=True)

        self.m["escolher_fundo_e_criar_video"].assert_called_once_with(
            "Rot", bot_main.NARRACAO_PATH, self.mm, cenas=cenas
        )

    def test_dry_run_registra_plano_scheduled_sem_upload(self):
        self.m["criar_plano_publicacao"].return_value = {
            "modo": "scheduled",
            "publish_at": "2026-12-13T21:00:00Z",
            "body": {"status": {"privacyStatus": "private", "publishAt": "2026-12-13T21:00:00Z"}},
        }
        with mock.patch.dict(os.environ, {"SHORTS_PUBLICATION_MODE": "scheduled"}):
            self._run(dry_run=True)
        self.m["fazer_upload_youtube"].assert_not_called()
        with open(bot_main.RUN_SUMMARY_PATH, encoding="utf-8") as arquivo:
            resumo = json.load(arquivo)
        self.assertEqual(resumo["publicacao"]["status"], "DRY_RUN")
        self.assertEqual(resumo["publicacao"]["publish_at"], "2026-12-13T21:00:00Z")
        self.assertEqual(resumo["publicacao"]["insert_body"]["status"]["privacyStatus"], "private")
        self.assertIn("publishAt", self.out)

    def test_agendamento_existente_notifica_conflito_sem_gravar_historico(self):
        self.upload_result = mock.Mock(
            video_id="id-agendado",
            status="AGENDADO",
            publish_at="2026-12-13T21:00:00Z",
            reutilizada=True,
            colisao_agendamento=True,
        )
        self.m["fazer_upload_youtube"].return_value = self.upload_result
        self.m["criar_plano_publicacao"].return_value = {
            "modo": "scheduled",
            "publish_at": "2026-12-14T21:00:00Z",
            "body": {"status": {"privacyStatus": "private", "publishAt": "2026-12-14T21:00:00Z"}},
        }
        self._run(dry_run=False)
        self.m["registrar_historico"].assert_not_called()
        resumo, titulo, video_id = self.m["notificar_resultado"].call_args.args
        self.assertTrue(resumo["publicacao"]["colisao_agendamento"])
        self.assertEqual((titulo, video_id), ("Tit", "id-agendado"))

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
