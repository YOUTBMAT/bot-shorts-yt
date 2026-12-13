"""Testes: video_composicao. Ver tests/README.md."""

import random
import unittest
from unittest import mock

from tests._helpers import FakeClip, FundoInvalidoError, _palavra, media_service, video_service  # noqa: E402



# ===========================================================================
# 7-8. Loop (vídeo menor) vs. corte (vídeo maior) que a duração alvo
# ===========================================================================
class TestPrepararClipDeFundo(unittest.TestCase):
    def test_video_menor_que_duracao_da_narracao_faz_loop(self):
        clip_curto = FakeClip(duration=3.0, size=(1920, 1080))
        chamadas_concat = []

        def fake_concatenate(clips, **kw):
            chamadas_concat.append(len(clips))
            duracao_total = sum(c.duration for c in clips)
            return FakeClip(duration=duracao_total, size=(1920, 1080))

        with mock.patch("services.video.composicao.VideoFileClip", return_value=clip_curto), mock.patch(
            "services.video.composicao.concatenate_videoclips", side_effect=fake_concatenate
        ), mock.patch("services.video.composicao.os.path.exists", return_value=True), mock.patch(
            "services.video.composicao._verificar_fundo_saudavel"
        ), mock.patch(
            "services.qa_audiovisual.detectar_intervalos_pretos", return_value=[]
        ), mock.patch(
            "services.video.composicao._redimensionar_para_vertical", side_effect=lambda c: c
        ):
            resultado = video_service._preparar_clip_de_fundo("curto.mp4", duracao_alvo=10.0, clips_para_fechar=[])

        self.assertTrue(chamadas_concat, "esperava que o loop (concatenate_videoclips) fosse acionado")
        self.assertGreaterEqual(chamadas_concat[0], 4)  # ceil(10/3) == 4 cópias
        self.assertAlmostEqual(resultado.duration, 10.0)

    def test_video_maior_que_duracao_da_narracao_corta_sem_loop(self):
        clip_longo = FakeClip(duration=30.0, size=(1920, 1080))

        with mock.patch("services.video.composicao.VideoFileClip", return_value=clip_longo), mock.patch(
            "services.video.composicao.concatenate_videoclips"
        ) as mock_concat, mock.patch("services.video.composicao.os.path.exists", return_value=True), mock.patch(
            "services.video.composicao._verificar_fundo_saudavel"
        ), mock.patch(
            "services.qa_audiovisual.detectar_intervalos_pretos", return_value=[]
        ), mock.patch(
            "services.video.composicao._redimensionar_para_vertical", side_effect=lambda c: c
        ):
            resultado = video_service._preparar_clip_de_fundo("longo.mp4", duracao_alvo=6.0, clips_para_fechar=[])

        mock_concat.assert_not_called()  # não precisa de loop
        # Fase 2 (item 12): com folga grande (30s de origem para 6s de
        # alvo), o ponto inicial agora VARIA em vez de ser sempre 0 — só a
        # DURAÇÃO do corte (sempre 6.0s) e os limites (nunca negativo, nunca
        # ultrapassa o fim do clipe) são garantidos.
        inicio_usado, fim_usado = clip_longo.subclip_chamado_com
        self.assertAlmostEqual(fim_usado - inicio_usado, 6.0)
        self.assertGreaterEqual(inicio_usado, 0.0)
        self.assertLessEqual(fim_usado, 30.0)
        self.assertAlmostEqual(resultado.duration, 6.0)

    def test_arquivo_inexistente_levanta_fundo_invalido(self):
        with mock.patch("services.video.composicao.os.path.exists", return_value=False):
            with self.assertRaises(FundoInvalidoError):
                video_service._preparar_clip_de_fundo("nao_existe.mp4", duracao_alvo=5.0, clips_para_fechar=[])

    def test_preto_no_meio_recorta_em_janela_limpa_com_margem(self):
        clip = FakeClip(duration=10.0)
        with mock.patch("services.video.composicao.VideoFileClip", return_value=clip), mock.patch(
            "services.video.composicao.os.path.exists", return_value=True
        ), mock.patch("services.video.composicao._verificar_fundo_saudavel"), mock.patch(
            "services.qa_audiovisual.detectar_intervalos_pretos",
            return_value=[{"inicio_s": 4.0, "fim_s": 5.0, "duracao_s": 1.0}],
        ), mock.patch(
            "services.video.composicao._redimensionar_para_vertical", side_effect=lambda c: c
        ):
            resultado = video_service._preparar_clip_de_fundo(
                "clip.mp4", duracao_alvo=4.0, clips_para_fechar=[]
            )

        self.assertAlmostEqual(clip.subclip_chamado_com[0], 5.2)
        self.assertAlmostEqual(clip.subclip_chamado_com[1], 9.2)
        self.assertAlmostEqual(resultado.duration, 4.0)

    def test_rejeita_clipe_sem_janela_limpa_suficiente(self):
        with mock.patch("services.video.composicao.VideoFileClip", return_value=FakeClip(duration=10.0)), mock.patch(
            "services.video.composicao.os.path.exists", return_value=True
        ), mock.patch("services.video.composicao._verificar_fundo_saudavel"), mock.patch(
            "services.qa_audiovisual.detectar_intervalos_pretos",
            return_value=[{"inicio_s": 2.0, "fim_s": 8.0, "duracao_s": 6.0}],
        ):
            with self.assertRaisesRegex(FundoInvalidoError, "não tem janela limpa"):
                video_service._preparar_clip_de_fundo(
                    "clip-ruim.mp4", duracao_alvo=5.0, clips_para_fechar=[]
                )

    def test_analise_cacheada_por_video_id_nao_roda_blackdetect_duas_vezes(self):
        import os
        import tempfile

        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "123.mp4")
            metadata = os.path.join(pasta, "metadata.json")
            with open(caminho, "wb") as arquivo:
                arquivo.write(b"fake video")
            provider = media_service.PexelsMediaProvider.__new__(media_service.PexelsMediaProvider)
            provider.cache_dir = pasta
            provider.metadata_path = metadata
            provider._metadata = {"123": {"caminho": caminho}}
            provider._fallbacks = []
            provider._analises_pretos = {}
            manager = media_service.MediaManager(
                provider=provider, provider_fallback=None, arquivo_historico=os.path.join(pasta, "history.json")
            )
            clip = FakeClip(duration=10.0)
            intervalos = [{"inicio_s": 4.0, "fim_s": 5.0, "duracao_s": 1.0}]
            with mock.patch("services.video.composicao.VideoFileClip", return_value=clip), mock.patch(
                "services.video.composicao.os.path.exists", side_effect=lambda item: item == caminho
            ), mock.patch("services.video.composicao._verificar_fundo_saudavel"), mock.patch(
                "services.qa_audiovisual.detectar_intervalos_pretos", return_value=intervalos
            ) as detectar, mock.patch(
                "services.video.composicao._redimensionar_para_vertical", side_effect=lambda c: c
            ):
                for _ in range(2):
                    video_service._preparar_clip_de_fundo(
                        caminho, duracao_alvo=4.0, clips_para_fechar=[], media_manager=manager
                    )

            detectar.assert_called_once_with(caminho, 10.0)
            self.assertEqual(manager.obter_analise_pretos(caminho, 10.0), intervalos)



# ===========================================================================
# 8b. _escolher_ponto_de_corte_temporal() — variação do ponto inicial do
#     corte quando há folga (Fase 2, item 12)
# ===========================================================================
class TestEscolherPontoDeCorteTemporal(unittest.TestCase):
    def test_folga_pequena_mantem_inicio_em_zero(self):
        # 6.5s de origem para 6.0s de alvo = 0.5s de folga, abaixo do
        # mínimo (BROLL_FOLGA_MINIMA_PARA_VARIAR_INICIO=1.0s) — mantém o
        # comportamento antigo (sempre começa em 0).
        ponto = video_service._escolher_ponto_de_corte_temporal(duracao_origem=6.5, duracao_alvo=6.0)
        self.assertEqual(ponto, 0.0)

    def test_folga_grande_varia_dentro_dos_limites_seguros(self):
        random.seed(42)
        for _ in range(50):
            ponto = video_service._escolher_ponto_de_corte_temporal(duracao_origem=60.0, duracao_alvo=6.0)
            self.assertGreaterEqual(ponto, 0.0)
            self.assertLessEqual(ponto + 6.0, 60.0)

    def test_folga_grande_produz_pontos_iniciais_diferentes_entre_chamadas(self):
        random.seed(7)
        pontos = {video_service._escolher_ponto_de_corte_temporal(60.0, 6.0) for _ in range(20)}
        self.assertGreater(len(pontos), 1)  # não é sempre o mesmo valor fixo

    def test_nunca_ultrapassa_duracao_de_origem(self):
        random.seed(1)
        for _ in range(50):
            ponto = video_service._escolher_ponto_de_corte_temporal(duracao_origem=8.0, duracao_alvo=6.0)
            self.assertLessEqual(ponto + 6.0, 8.0 + 1e-9)




# ===========================================================================
# 9. Formato final 1080x1920 (geometria)
# ===========================================================================
class TestGeometriaVertical(unittest.TestCase):
    def test_constantes_produzem_1080x1920(self):
        altura_esperada = round(video_service.VIDEO_WIDTH / video_service.ASPECT_RATIO)
        self.assertEqual(video_service.VIDEO_WIDTH, 1080)
        self.assertEqual(altura_esperada, 1920)




# ===========================================================================
# 13. normalize_frame_size() — utilitário central de normalização de
#     dimensões (Problema 4/5 da auditoria: broadcasting entre frame e
#     máscara de tamanhos ligeiramente diferentes)
# ===========================================================================
class TestNormalizeFrameSize(unittest.TestCase):
    def test_bug_original_frame_1921_mask_1918_normalizam_para_o_mesmo_alvo(self):
        import numpy as np

        frame = np.zeros((1921, 1080, 3), dtype="uint8")
        mascara = np.ones((1918, 1080), dtype="float32")

        frame_norm = video_service.normalize_frame_size(frame, altura=1920, largura=1080)
        mascara_norm = video_service.normalize_frame_size(mascara, altura=1920, largura=1080)

        self.assertEqual(frame_norm.shape, (1920, 1080, 3))
        self.assertEqual(mascara_norm.shape, (1920, 1080))
        # Depois de normalizados, a operação que antes quebrava
        # (broadcasting entre frame e máscara) passa a funcionar.
        resultado = frame_norm.astype("float32") * mascara_norm[..., None]
        self.assertEqual(resultado.shape, (1920, 1080, 3))

    def test_mascara_grayscale_h_w(self):
        import numpy as np

        mascara = np.ones((100, 50), dtype="float32")
        resultado = video_service.normalize_frame_size(mascara, altura=90, largura=60)
        self.assertEqual(resultado.shape, (90, 60))

    def test_mascara_h_w_1(self):
        import numpy as np

        mascara = np.ones((100, 50, 1), dtype="float32")
        resultado = video_service.normalize_frame_size(mascara, altura=90, largura=60)
        self.assertEqual(resultado.shape, (90, 60, 1))

    def test_frame_rgb_h_w_3(self):
        import numpy as np

        frame = np.zeros((100, 50, 3), dtype="uint8")
        resultado = video_service.normalize_frame_size(frame, altura=110, largura=45)
        self.assertEqual(resultado.shape, (110, 45, 3))

    def test_frame_rgba_h_w_4(self):
        import numpy as np

        frame = np.zeros((100, 50, 4), dtype="uint8")
        resultado = video_service.normalize_frame_size(frame, altura=95, largura=55)
        self.assertEqual(resultado.shape, (95, 55, 4))

    def test_dimensoes_impares(self):
        import numpy as np

        frame = np.zeros((101, 51, 3), dtype="uint8")
        resultado = video_service.normalize_frame_size(frame, altura=100, largura=50)
        self.assertEqual(resultado.shape, (100, 50, 3))

        frame_menor = np.zeros((99, 49, 3), dtype="uint8")
        resultado_menor = video_service.normalize_frame_size(frame_menor, altura=100, largura=50)
        self.assertEqual(resultado_menor.shape, (100, 50, 3))

    def test_ja_no_tamanho_certo_retorna_sem_alterar_conteudo(self):
        import numpy as np

        frame = np.arange(100 * 50 * 3, dtype="uint8").reshape(100, 50, 3)
        resultado = video_service.normalize_frame_size(frame, altura=100, largura=50)
        self.assertTrue((resultado == frame).all())

    def test_padding_replica_borda_em_vez_de_inventar_preto(self):
        import numpy as np

        frame = np.full((10, 10, 3), 200, dtype="uint8")
        resultado = video_service.normalize_frame_size(frame, altura=12, largura=10)
        # As linhas adicionadas (padding) replicam a borda (200), nunca
        # viram preto artificial (0) — não é um "broadcast artificial".
        self.assertTrue((resultado[0] == 200).all())
        self.assertTrue((resultado[-1] == 200).all())




# ===========================================================================
# 14. _redimensionar_para_vertical() — consistência de dimensões entre
#     vídeos de fundo de aspect ratios de origem diferentes (causa raiz do
#     bug de broadcasting: cada segmento de B-roll podia terminar com uma
#     altura ligeiramente diferente)
# ===========================================================================
class FakeVideoClipGeometria:
    """Fake mínimo de VideoFileClip que reproduz o MESMO arredondamento
    (`int(round(...))`) que o MoviePy real usa em `.crop()`/`.resize()` —
    necessário para reproduzir de verdade a divergência de 1-3px entre
    vídeos de origem diferentes que motivou o bug."""

    def __init__(self, size):
        self.size = size  # (largura, altura), convenção do MoviePy

    def crop(self, x1=0, y1=0, width=None, height=None):
        w = int(round(width)) if width is not None else self.size[0]
        h = int(round(height)) if height is not None else self.size[1]
        return FakeVideoClipGeometria((w, h))

    def resize(self, width=None, height=None):
        w, h = self.size
        if width is not None:
            fator = width / w
            return FakeVideoClipGeometria((int(round(width)), int(round(h * fator))))
        if height is not None:
            fator = height / h
            return FakeVideoClipGeometria((int(round(w * fator)), int(round(height))))
        return FakeVideoClipGeometria(self.size)

    def fl_image(self, func):
        import numpy as np

        largura, altura = self.size
        frame_fake = np.zeros((altura, largura, 3), dtype="uint8")
        novo_frame = func(frame_fake)
        nova_altura, nova_largura = novo_frame.shape[:2]
        return FakeVideoClipGeometria((nova_largura, nova_altura))




class TestRedimensionarParaVerticalConsistencia(unittest.TestCase):
    def _tamanho_final(self, largura_original, altura_original):
        with mock.patch("services.video.efeitos._debug_registrar"):
            resultado = video_service._redimensionar_para_vertical(
                FakeVideoClipGeometria((largura_original, altura_original))
            )
        return resultado.size

    def test_varios_aspect_ratios_de_origem_produzem_sempre_o_mesmo_tamanho(self):
        # Resoluções de origem bem diferentes (típicas de B-roll do Pexels
        # e de bibliotecas locais) — TODAS precisam terminar EXATAMENTE no
        # mesmo canvas, senão a concatenação de segmentos volta a poder
        # gerar o `operands could not be broadcast together` original.
        origens = [
            (1920, 1080),  # 16:9 "padrão" do Pexels
            (1280, 720),
            (3840, 2160),  # 4K
            (1080, 1350),  # já quase vertical, mas não exatamente 9:16
            (1000, 563),   # aspect ratio "estranho", gera crop fracionário
            (1917, 1079),  # ímpar, propositalmente feito pra estressar o arredondamento
        ]
        for largura, altura in origens:
            with self.subTest(origem=(largura, altura)):
                tamanho_final = self._tamanho_final(largura, altura)
                self.assertEqual(tamanho_final, (video_service.VIDEO_WIDTH, video_service.VIDEO_HEIGHT))

    def test_altura_alvo_e_1920_para_largura_1080(self):
        self.assertEqual(video_service.VIDEO_HEIGHT, 1920)




class TestMontarFundoMultiploPoolLazy(unittest.TestCase):
    def _cenario_2_trechos(self):
        segmentos = [(0.0, 3.0), (3.0, 6.0)]
        palavras = [_palavra("um", 0.0, 0.5, 0), _palavra("dois", 3.0, 3.5, 1)]
        return segmentos, palavras, []

    def test_pool_nao_e_buscado_quando_contextual_atende_todos_os_trechos(self):
        segmentos, palavras, grupos = self._cenario_2_trechos()
        manager = mock.MagicMock()
        manager.escolher_videos_contextuais.side_effect = [["c1.mp4"], ["c2.mp4"]]

        with mock.patch("services.video.composicao._preparar_clip_de_fundo", return_value=FakeClip()), mock.patch(
            "services.video.composicao._aplicar_ken_burns", side_effect=lambda clip, *a, **k: clip
        ), mock.patch("services.video.composicao.concatenate_videoclips", side_effect=lambda clips, **kw: FakeClip()), mock.patch(
            "builtins.print"
        ):
            _, caminhos_usados = video_service._montar_fundo_multiplo(
                segmentos, [], grupos, palavras, "roteiro", [], manager
            )

        manager.escolher_videos.assert_not_called()  # pré-busca nunca foi necessária
        self.assertEqual(caminhos_usados, ["c1.mp4", "c2.mp4"])

    def test_pool_e_buscado_sob_demanda_quando_contextual_falha_num_trecho(self):
        segmentos, palavras, grupos = self._cenario_2_trechos()
        manager = mock.MagicMock()
        manager.escolher_videos_contextuais.side_effect = [["c1.mp4"], []]
        manager.escolher_videos.return_value = ["reserva.mp4"]

        with mock.patch("services.video.composicao._preparar_clip_de_fundo", return_value=FakeClip()), mock.patch(
            "services.video.composicao._aplicar_ken_burns", side_effect=lambda clip, *a, **k: clip
        ), mock.patch("services.video.composicao.concatenate_videoclips", side_effect=lambda clips, **kw: FakeClip()), mock.patch(
            "builtins.print"
        ):
            _, caminhos_usados = video_service._montar_fundo_multiplo(
                segmentos, [], grupos, palavras, "roteiro", [], manager
            )

        manager.escolher_videos.assert_called_once_with(
            contexto="roteiro", quantidade=video_service.BROLL_MAX_SEGMENTOS
        )
        self.assertEqual(caminhos_usados, ["c1.mp4", "reserva.mp4"])

    def test_segundo_contextual_e_tentado_antes_do_pool(self):
        segmentos = [(0.0, 3.0)]
        palavras = [_palavra("um", 0.0, 0.5, 0)]
        manager = mock.MagicMock()
        manager.escolher_videos_contextuais.return_value = ["c1.mp4", "c2.mp4"]
        tentados = []

        def preparar(caminho, *_args):
            tentados.append(caminho)
            if caminho == "c1.mp4":
                raise FundoInvalidoError("região preta")
            return FakeClip()

        with mock.patch("services.video.composicao._preparar_clip_de_fundo", side_effect=preparar), mock.patch(
            "services.video.composicao._aplicar_ken_burns", side_effect=lambda clip, *a, **k: clip
        ), mock.patch("builtins.print"):
            _, caminhos_usados = video_service._montar_fundo_multiplo(
                segmentos, [], [], palavras, "roteiro", [], manager
            )

        self.assertEqual(tentados, ["c1.mp4", "c2.mp4"])
        self.assertEqual(caminhos_usados, ["c2.mp4"])
        manager.escolher_videos.assert_not_called()
        manager.escolher_videos_fallback.assert_not_called()

    def test_clipe_sem_janela_limpa_e_descartado_para_tentar_proximo_contextual(self):
        manager = mock.MagicMock()
        manager.escolher_videos_contextuais.return_value = ["sem_janela.mp4", "limpo.mp4"]
        tentados = []

        def preparar(caminho, *_args):
            tentados.append(caminho)
            if caminho == "sem_janela.mp4":
                raise FundoInvalidoError("não tem janela limpa")
            return FakeClip()

        with mock.patch("services.video.composicao._preparar_clip_de_fundo", side_effect=preparar), mock.patch(
            "services.video.composicao._aplicar_ken_burns", side_effect=lambda clip, *a, **k: clip
        ), mock.patch("builtins.print"):
            _, usados = video_service._montar_fundo_multiplo(
                [(0.0, 3.0)], [], [], [_palavra("tema", 0.0, 0.5, 0)], "roteiro", [], manager
            )

        self.assertEqual(tentados, ["sem_janela.mp4", "limpo.mp4"])
        self.assertEqual(usados, ["limpo.mp4"])
        manager.escolher_videos.assert_not_called()

    def test_pool_e_buscado_apenas_uma_vez_mesmo_com_varios_trechos_sem_contextual(self):
        segmentos = [(0.0, 2.0), (2.0, 4.0), (4.0, 6.0)]
        palavras = [_palavra("um", 0.0, 0.5, 0)]
        manager = mock.MagicMock()
        manager.escolher_videos_contextuais.return_value = []
        manager.escolher_videos.return_value = ["reserva.mp4"]

        with mock.patch("services.video.composicao._preparar_clip_de_fundo", return_value=FakeClip()), mock.patch(
            "services.video.composicao._aplicar_ken_burns", side_effect=lambda clip, *a, **k: clip
        ), mock.patch("services.video.composicao.concatenate_videoclips", side_effect=lambda clips, **kw: FakeClip()), mock.patch(
            "builtins.print"
        ):
            video_service._montar_fundo_multiplo(segmentos, [], [], palavras, "roteiro", [], manager)

        manager.escolher_videos.assert_called_once()

    def test_tenta_todos_contextuais_antes_do_pool_e_usa_fundo_local(self):
        segmentos = [(0.0, 3.0)]
        palavras = [_palavra("um", 0.0, 0.5, 0)]
        manager = mock.MagicMock()
        manager.escolher_videos_contextuais.return_value = ["contexto1.mp4", "contexto2.mp4"]
        manager.escolher_videos.return_value = ["reserva.mp4"]
        manager.escolher_videos_fallback.return_value = ["fundo.mp4"]
        tentados = []

        def preparar(caminho, *_args):
            tentados.append(caminho)
            if caminho != "fundo.mp4":
                raise FundoInvalidoError("região preta")
            return FakeClip()

        with mock.patch("services.video.composicao._preparar_clip_de_fundo", side_effect=preparar), mock.patch(
            "services.video.composicao._aplicar_ken_burns", side_effect=lambda clip, *a, **k: clip
        ), mock.patch("builtins.print"):
            _, caminhos_usados = video_service._montar_fundo_multiplo(
                segmentos, [], [], palavras, "roteiro", [], manager
            )

        self.assertEqual(tentados, ["contexto1.mp4", "contexto2.mp4", "reserva.mp4", "fundo.mp4"])
        self.assertEqual(caminhos_usados, ["fundo.mp4"])
        manager.escolher_videos_fallback.assert_called_once_with(contexto="roteiro")

    def test_primeiro_trecho_falha_depois_de_esgotar_pool_local(self):
        segmentos = [(0.0, 3.0)]
        palavras = [_palavra("um", 0.0, 0.5, 0)]
        manager = mock.MagicMock()
        manager.escolher_videos_contextuais.return_value = ["contexto1.mp4", "contexto2.mp4"]
        manager.escolher_videos.return_value = ["reserva.mp4"]
        manager.escolher_videos_fallback.return_value = ["local1.mp4", "fundo.mp4"]
        tentados = []

        def preparar(caminho, *_args):
            tentados.append(caminho)
            raise FundoInvalidoError("região preta")

        with mock.patch("services.video.composicao._preparar_clip_de_fundo", side_effect=preparar), mock.patch(
            "services.video.composicao._aplicar_ken_burns"
        ) as ken_burns, mock.patch("builtins.print") as imprimir, self.assertRaises(FundoInvalidoError):
            video_service._montar_fundo_multiplo(
                segmentos, [], [], palavras, "roteiro", [], manager
            )

        self.assertEqual(
            tentados, ["contexto1.mp4", "contexto2.mp4", "reserva.mp4", "local1.mp4", "fundo.mp4"]
        )
        ken_burns.assert_not_called()
        self.assertTrue(any("provider fallback local" in str(chamada) for chamada in imprimir.call_args_list))

    def test_pool_falho_reutiliza_ultimo_broll_valido_nos_trechos_seguinte(self):
        segmentos, palavras, grupos = self._cenario_2_trechos()
        manager = mock.MagicMock()
        manager.escolher_videos_contextuais.side_effect = [["bom.mp4"], []]
        manager.escolher_videos.side_effect = RuntimeError("fallback local vazio")

        with mock.patch("services.video.composicao._preparar_clip_de_fundo", return_value=FakeClip()) as preparar, mock.patch(
            "services.video.composicao._aplicar_ken_burns", side_effect=lambda clip, *a, **k: clip
        ), mock.patch("services.video.composicao.concatenate_videoclips", side_effect=lambda clips, **kw: FakeClip()), mock.patch(
            "builtins.print"
        ):
            _, caminhos_usados = video_service._montar_fundo_multiplo(
                segmentos, [], grupos, palavras, "roteiro", [], manager
            )

        self.assertEqual(caminhos_usados, ["bom.mp4", "bom.mp4"])
        self.assertEqual([chamada.args[0] for chamada in preparar.call_args_list], ["bom.mp4", "bom.mp4"])
        manager.escolher_videos_fallback.assert_not_called()

    def test_sem_media_manager_e_pool_vazio_levanta_fundo_invalido_imediatamente(self):
        segmentos, palavras, grupos = self._cenario_2_trechos()
        with self.assertRaises(FundoInvalidoError):
            video_service._montar_fundo_multiplo(segmentos, [], grupos, palavras, "roteiro", [], None)

    def test_sem_media_manager_com_pool_pre_populado_funciona_como_antes(self):
        segmentos, palavras, grupos = self._cenario_2_trechos()
        with mock.patch("services.video.composicao._preparar_clip_de_fundo", return_value=FakeClip()), mock.patch(
            "services.video.composicao._aplicar_ken_burns", side_effect=lambda clip, *a, **k: clip
        ), mock.patch("services.video.composicao.concatenate_videoclips", side_effect=lambda clips, **kw: FakeClip()), mock.patch(
            "builtins.print"
        ):
            _, caminhos_usados = video_service._montar_fundo_multiplo(
                segmentos, ["pool.mp4"], grupos, palavras, "roteiro", [], None
            )
        self.assertEqual(caminhos_usados, ["pool.mp4", "pool.mp4"])


if __name__ == "__main__":
    unittest.main()


class TestFundoComBarrasPretas(unittest.TestCase):
    def _clip(self, frame):
        clip = mock.MagicMock()
        clip.duration = 4.0
        clip.get_frame.return_value = frame
        return clip

    def test_letterbox_e_descartado(self):
        import numpy as np
        from services.video import composicao
        from models.media import FundoInvalidoError
        frame = np.full((100, 100, 3), 200, dtype=np.uint8)
        frame[:, :50] = 0  # metade da largura preta
        with self.assertRaises(FundoInvalidoError):
            composicao._verificar_fundo_saudavel(self._clip(frame), "x.mp4")

    def test_fundo_normal_passa(self):
        import numpy as np
        from services.video import composicao
        frame = np.full((100, 100, 3), 200, dtype=np.uint8)
        composicao._verificar_fundo_saudavel(self._clip(frame), "x.mp4")
