"""Testes: media_manager. Ver tests/README.md."""

import os
import unittest
from unittest import mock

from tests._helpers import FakeMediaProvider, _media_item, media_service, video_service  # noqa: E402



# ===========================================================================
# 3. Fallback Pexels -> Local
# ===========================================================================
class TestFallbackPexelsParaLocal(unittest.TestCase):
    def test_primario_falha_usa_fallback(self):
        primario = FakeMediaProvider(falha_listar=RuntimeError("Pexels indisponível"))
        item_local = _media_item("assets/videos/local1.mp4")
        fallback = FakeMediaProvider(itens=[item_local])

        manager = media_service.MediaManager(
            provider=primario, provider_fallback=fallback, arquivo_historico="/tmp/hist_teste_1.json"
        )
        with mock.patch("builtins.print"):
            resultado = manager.escolher_video(contexto="qualquer roteiro")

        self.assertEqual(resultado, "assets/videos/local1.mp4")

    def test_sem_fallback_propaga_erro(self):
        primario = FakeMediaProvider(falha_listar=RuntimeError("Pexels indisponível"))
        manager = media_service.MediaManager(
            provider=primario, provider_fallback=None, arquivo_historico="/tmp/hist_teste_2.json"
        )
        with self.assertRaises(RuntimeError):
            manager.escolher_video(contexto="qualquer roteiro")

    def test_factory_usa_provedores_reais_pexels_e_local(self):
        with mock.patch.dict(os.environ, {"PEXELS_API_KEY": "chave-de-teste"}):
            manager = media_service._criar_media_manager()

        self.assertIsInstance(manager.provider, media_service.PexelsMediaProvider)
        self.assertIsInstance(manager.provider_fallback, media_service.LocalMediaProvider)

    def test_factory_sem_chave_usa_provedor_local_real(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            manager = media_service._criar_media_manager()

        self.assertIsInstance(manager.provider, media_service.LocalMediaProvider)
        self.assertIsNone(manager.provider_fallback)




# ===========================================================================
# 4-6. escolher_videos() com pools de tamanhos diferentes
# ===========================================================================
class TestEscolherVideosPool(unittest.TestCase):
    def _manager_com_pool(self, quantidade_itens: int, arquivo_historico: str) -> "services.media_service.MediaManager":
        itens = [_media_item(f"video{i}.mp4") for i in range(quantidade_itens)]
        provider = FakeMediaProvider(itens=itens)
        return media_service.MediaManager(provider=provider, provider_fallback=None, arquivo_historico=arquivo_historico)

    def test_apenas_1_video_valido_reaproveita_sem_travar(self):
        manager = self._manager_com_pool(1, "/tmp/hist_teste_4.json")
        with mock.patch("builtins.print"):
            escolhidos = manager.escolher_videos(contexto="x", quantidade=5)
        self.assertEqual(len(escolhidos), 5)
        self.assertTrue(all(caminho == "video0.mp4" for caminho in escolhidos))

    def test_2_videos_validos_alterna_entre_eles(self):
        manager = self._manager_com_pool(2, "/tmp/hist_teste_5.json")
        with mock.patch("builtins.print"):
            escolhidos = manager.escolher_videos(contexto="x", quantidade=4)
        self.assertEqual(len(escolhidos), 4)
        self.assertEqual(set(escolhidos), {"video0.mp4", "video1.mp4"})

    def test_6_videos_validos_todos_distintos(self):
        manager = self._manager_com_pool(6, "/tmp/hist_teste_6.json")
        with mock.patch("builtins.print"):
            escolhidos = manager.escolher_videos(contexto="x", quantidade=6)
        self.assertEqual(len(escolhidos), 6)
        self.assertEqual(len(set(escolhidos)), 6)  # nenhuma repetição quando não é necessário

    def test_nenhum_video_disponivel_levanta_erro(self):
        manager = media_service.MediaManager(
            provider=FakeMediaProvider(itens=[]), provider_fallback=None, arquivo_historico="/tmp/hist_teste_7.json"
        )
        with self.assertRaises(RuntimeError):
            manager.escolher_videos(contexto="x", quantidade=3)

    def test_falha_do_provider_fallback_e_logada(self):
        manager = media_service.MediaManager(
            provider=FakeMediaProvider(itens=[]),
            provider_fallback=FakeMediaProvider(falha_listar=RuntimeError("local indisponível")),
            arquivo_historico="/tmp/hist_teste_fallback_log.json",
        )
        with mock.patch("builtins.print") as imprimir:
            with self.assertRaises(RuntimeError):
                manager.escolher_videos(contexto="x", quantidade=1)

        self.assertTrue(any("local indisponível" in str(chamada) for chamada in imprimir.call_args_list))




# ===========================================================================
# 11. Mídia descartada não entra no histórico
# ===========================================================================
class TestHistoricoRespeitaDescarte(unittest.TestCase):
    def test_descartar_nao_confirma_uso(self):
        item = _media_item("video_ruim.mp4")
        provider = FakeMediaProvider(itens=[item])
        manager = media_service.MediaManager(
            provider=provider, provider_fallback=None, arquivo_historico="/tmp/hist_teste_11.json"
        )
        with mock.patch("builtins.print"):
            caminho = manager.escolher_video(contexto="x")
        manager.descartar(caminho)

        self.assertNotIn(caminho, manager._historico)
        self.assertEqual(len(provider.descartados), 1)
        self.assertEqual(provider.descartados[0].caminho, caminho)

    def test_confirmar_uso_registra_no_historico(self):
        item = _media_item("video_bom.mp4")
        provider = FakeMediaProvider(itens=[item])
        manager = media_service.MediaManager(
            provider=provider, provider_fallback=None, arquivo_historico="/tmp/hist_teste_12.json"
        )
        with mock.patch("builtins.print"):
            caminho = manager.escolher_video(contexto="x")
        with mock.patch.object(media_service.MediaManager, "_salvar_historico"):
            manager.confirmar_uso(caminho)

        self.assertIn(caminho, manager._historico)




# ===========================================================================
# 12. Retry não escolhe imediatamente o vídeo já usado/descartado
# ===========================================================================
class TestRetryNaoRepeteImediatamente(unittest.TestCase):
    def test_escolher_videos_prioriza_ineditos_antes_de_repetir(self):
        itens = [_media_item(f"video{i}.mp4") for i in range(3)]
        provider = FakeMediaProvider(itens=itens)
        manager = media_service.MediaManager(
            provider=provider, provider_fallback=None, arquivo_historico="/tmp/hist_teste_13.json"
        )
        with mock.patch("builtins.print"):
            escolhidos = manager.escolher_videos(contexto="x", quantidade=3)

        # Com exatamente 3 candidatos válidos para 3 pedidos, não deveria
        # ter NENHUMA repetição.
        self.assertEqual(len(set(escolhidos)), 3)

    def test_definir_segmentos_broll_nao_corta_no_meio_de_legenda(self):
        pontos_de_corte = [0.0, 5.0, 11.0, 18.0, 25.0]
        segmentos = video_service._definir_segmentos_broll(pontos_de_corte, duracao_total=30.0)

        # Invariante real: todo LIMITE de segmento tem que ser um dos
        # pontos de corte originais (ou 0/duração total) — nunca um corte
        # novo "no meio" de um grupo de legenda. O inverso não precisa ser
        # verdade (nem todo ponto de corte vira limite de segmento: pontos
        # muito próximos são fundidos até chegar perto da duração alvo).
        pontos_validos = set(pontos_de_corte) | {0.0, 30.0}
        limites_dos_segmentos = {inicio for inicio, _fim in segmentos} | {fim for _inicio, fim in segmentos}
        for limite in limites_dos_segmentos:
            self.assertIn(limite, pontos_validos, f"limite de segmento {limite}s não é um ponto de corte válido")

        # E os segmentos têm que cobrir o vídeo inteiro sem buraco/overlap.
        segmentos_ordenados = sorted(segmentos)
        self.assertEqual(segmentos_ordenados[0][0], 0.0)
        self.assertEqual(segmentos_ordenados[-1][1], 30.0)
        for (_, fim_atual), (inicio_prox, _) in zip(segmentos_ordenados, segmentos_ordenados[1:]):
            self.assertEqual(fim_atual, inicio_prox)

    def test_definir_segmentos_broll_respeita_teto_maximo(self):
        pontos_de_corte = [float(i) for i in range(0, 40, 2)]  # muitos pontos, 2 em 2 segundos
        segmentos = video_service._definir_segmentos_broll(pontos_de_corte, duracao_total=40.0)
        self.assertLessEqual(len(segmentos), video_service.BROLL_MAX_SEGMENTOS)

    def test_definir_segmentos_broll_video_curto_gera_1_segmento(self):
        segmentos = video_service._definir_segmentos_broll([], duracao_total=4.0)
        self.assertEqual(segmentos, [(0.0, 4.0)])




# ===========================================================================
# 18. _pontuar_candidato_broll() — score de relevância/qualidade/
#     orientação/duração/diversidade (Fase 2, item 9)
# ===========================================================================
class TestPontuarCandidatoBroll(unittest.TestCase):
    def _video(self, **overrides):
        base = {"id": 1, "width": 1920, "height": 1080, "duration": 12}
        base.update(overrides)
        return base

    def _arquivo(self, **overrides):
        base = {"width": 1920, "height": 1080}
        base.update(overrides)
        return base

    def test_resolucao_maior_pontua_mais(self):
        video = self._video()
        candidato_a = self._arquivo(width=1280)
        candidato_b = self._arquivo(width=1920)
        score_a = media_service._pontuar_candidato_broll(video, candidato_a, 0, 4, duracao_alvo=6.0)
        score_b = media_service._pontuar_candidato_broll(video, candidato_b, 0, 4, duracao_alvo=6.0)
        self.assertGreater(score_b, score_a)

    def test_vertical_pontua_mais_que_horizontal(self):
        arquivo = self._arquivo()
        video_vertical = self._video(width=1080, height=1920)
        video_horizontal = self._video(width=1920, height=1080)
        score_vertical = media_service._pontuar_candidato_broll(video_vertical, arquivo, 0, 4, duracao_alvo=6.0)
        score_horizontal = media_service._pontuar_candidato_broll(video_horizontal, arquivo, 0, 4, duracao_alvo=6.0)
        self.assertGreater(score_vertical, score_horizontal)

    def test_query_mais_relevante_pontua_mais_que_a_ultima_da_cascata(self):
        video = self._video()
        arquivo = self._arquivo()
        score_primeira_query = media_service._pontuar_candidato_broll(video, arquivo, 0, 4, duracao_alvo=6.0)
        score_ultima_query = media_service._pontuar_candidato_broll(video, arquivo, 3, 4, duracao_alvo=6.0)
        self.assertGreater(score_primeira_query, score_ultima_query)

    def test_video_ja_usado_pontua_menos_mas_nao_zera(self):
        video = self._video(id=42)
        arquivo = self._arquivo()
        score_inedito = media_service._pontuar_candidato_broll(video, arquivo, 0, 4, duracao_alvo=6.0, ja_usados=set())
        score_repetido = media_service._pontuar_candidato_broll(
            video, arquivo, 0, 4, duracao_alvo=6.0, ja_usados={"42"}
        )
        self.assertGreater(score_inedito, score_repetido)
        # penalidade é leve (peso 5%), nunca elimina o candidato
        self.assertGreater(score_repetido, 0.0)

    def test_duracao_com_folga_confortavel_pontua_mais_que_no_limite(self):
        arquivo = self._arquivo()
        video_no_limite = self._video(duration=6.0)  # exatamente a duração do trecho
        video_com_folga = self._video(duration=14.0)  # ~2.3x a duração do trecho
        score_no_limite = media_service._pontuar_candidato_broll(video_no_limite, arquivo, 0, 4, duracao_alvo=6.0)
        score_com_folga = media_service._pontuar_candidato_broll(video_com_folga, arquivo, 0, 4, duracao_alvo=6.0)
        self.assertGreater(score_com_folga, score_no_limite)

    def test_path_do_video_usado_aplica_penalidade_ao_id_pexels_correspondente(self):
        arquivo = self._arquivo()
        video_usado = self._video(id=42)
        video_novo = self._video(id=43)
        for video in (video_usado, video_novo):
            video["video_files"] = [
                {"width": 1920, "height": 1080, "fps": 30, "link": f"https://cdn/{video['id']}.mp4"}
            ]

        provider = media_service.PexelsMediaProvider.__new__(media_service.PexelsMediaProvider)
        provider.api_key = "chave-de-teste"
        provider.cache_dir = "/tmp/cache_teste_score_path"
        provider.metadata_path = "/tmp/cache_teste_score_path/metadata.json"
        provider._metadata = {}
        provider._rejeitados_nesta_execucao = set()
        provider._cache_busca_execucao = {
            ("q1", "portrait"): [video_usado, video_novo],
            ("q1", "landscape"): [],
        }
        provider._downloads_nesta_execucao = 0
        with mock.patch.object(provider, "_baixar_arquivo", return_value=True), mock.patch.object(
            provider, "_salvar_metadata"
        ), mock.patch("builtins.print"):
            itens = provider._buscar_com_fallback_de_queries(
                ["q1"], duracao_alvo=6.0, ids_evitar={"/tmp/cache_teste_score_path/42.mp4"}
            )

        self.assertEqual(os.path.basename(itens[0].caminho), "43.mp4")




# ===========================================================================
# 20. MediaManager.escolher_video_contextual() — nunca lança exceção,
#     cai para o fallback, respeita diversidade (Fase 2, itens 10/21)
# ===========================================================================
class FakeMediaProviderContextual(media_service.MediaProvider):
    """Fake que sabe responder de forma diferente conforme o texto — usado
    para testar que `escolher_video_contextual` realmente repassa o texto
    do trecho ao provider, e não apenas ignora (como o `FakeMediaProvider`
    genérico, que herda o comportamento default)."""

    def __init__(self, resposta_por_texto=None, itens_padrao=None, falha=None):
        self.resposta_por_texto = resposta_por_texto or {}
        self.itens_padrao = itens_padrao or []
        self.falha = falha
        self.chamadas: List[Tuple[str, float, set]] = []

    def listar_videos(self, contexto=None):
        return list(self.itens_padrao)

    def listar_videos_contextual(self, texto, duracao_alvo, ids_evitar=None, contexto=""):
        self.chamadas.append((texto, duracao_alvo, ids_evitar))
        if self.falha:
            raise self.falha
        return list(self.resposta_por_texto.get(texto, self.itens_padrao))

    def validar_video(self, item):
        return True




class TestEscolherVideoContextual(unittest.TestCase):
    def test_relevancia_contextual_prevalece_sobre_historico(self):
        melhor = media_service.MediaItem("melhor.mp4", "pexels", "video", pontuacao=90.0)
        pior = media_service.MediaItem("pior.mp4", "pexels", "video", pontuacao=50.0)
        provider = FakeMediaProviderContextual(itens_padrao=[pior, melhor])
        manager = media_service.MediaManager(
            provider=provider, provider_fallback=None, arquivo_historico="/tmp/hist_ctx_score.json"
        )
        manager._historico = ["melhor.mp4"]

        with mock.patch("builtins.print"):
            resultado = manager.escolher_video_contextual("tema", duracao_alvo=6.0)

        self.assertEqual(resultado, "melhor.mp4")

    def test_retorna_todos_os_candidatos_contextuais_em_ordem_de_relevancia(self):
        melhor = media_service.MediaItem("melhor.mp4", "pexels", "video", pontuacao=90.0)
        pior = media_service.MediaItem("pior.mp4", "pexels", "video", pontuacao=50.0)
        provider = FakeMediaProviderContextual(itens_padrao=[pior, melhor])
        manager = media_service.MediaManager(
            provider=provider, provider_fallback=None, arquivo_historico="/tmp/hist_ctx_all.json"
        )

        with mock.patch("builtins.print"):
            resultado = manager.escolher_videos_contextuais("tema", duracao_alvo=6.0)

        self.assertEqual(resultado, ["melhor.mp4", "pior.mp4"])

    def test_lista_todos_os_candidatos_validos_do_provider_fallback(self):
        itens = [_media_item("local1.mp4"), _media_item("local2.mp4")]
        fallback = FakeMediaProvider(itens=itens)
        manager = media_service.MediaManager(
            provider=FakeMediaProvider(itens=[]),
            provider_fallback=fallback,
            arquivo_historico="/tmp/hist_ctx_fallback_all.json",
        )

        self.assertEqual(manager.escolher_videos_fallback("roteiro"), ["local1.mp4", "local2.mp4"])

    def test_lista_fallback_local_quando_local_e_o_provider_primario(self):
        provider = media_service.LocalMediaProvider()
        itens = [_media_item(f"local{i}.mp4") for i in range(8)]
        manager = media_service.MediaManager(provider=provider, provider_fallback=None)
        with mock.patch.object(provider, "listar_videos", return_value=itens), mock.patch.object(
            provider, "validar_video", return_value=True
        ):
            resultado = manager.escolher_videos_fallback("roteiro")

        self.assertEqual(resultado, [item.caminho for item in itens])

    def test_repassa_texto_e_duracao_ao_provider(self):
        item = _media_item("saturno.mp4")
        provider = FakeMediaProviderContextual(resposta_por_texto={"saturno tem aneis": [item]})
        manager = media_service.MediaManager(
            provider=provider, provider_fallback=None, arquivo_historico="/tmp/hist_ctx_1.json"
        )

        with mock.patch("builtins.print"):
            resultado = manager.escolher_video_contextual("saturno tem aneis", duracao_alvo=6.0)

        self.assertEqual(resultado, "saturno.mp4")
        self.assertEqual(provider.chamadas[0][0], "saturno tem aneis")
        self.assertEqual(provider.chamadas[0][1], 6.0)

    def test_primario_sem_candidato_cai_para_fallback(self):
        primario = FakeMediaProviderContextual(itens_padrao=[])
        item_local = _media_item("assets/videos/local.mp4")
        fallback = FakeMediaProviderContextual(itens_padrao=[item_local])
        manager = media_service.MediaManager(
            provider=primario, provider_fallback=fallback, arquivo_historico="/tmp/hist_ctx_2.json"
        )

        with mock.patch("builtins.print"):
            resultado = manager.escolher_video_contextual("qualquer texto", duracao_alvo=6.0)

        self.assertEqual(resultado, "assets/videos/local.mp4")

    def test_primario_levanta_excecao_cai_para_fallback_sem_propagar(self):
        primario = FakeMediaProviderContextual(falha=RuntimeError("Pexels fora do ar"))
        item_local = _media_item("assets/videos/local.mp4")
        fallback = FakeMediaProviderContextual(itens_padrao=[item_local])
        manager = media_service.MediaManager(
            provider=primario, provider_fallback=fallback, arquivo_historico="/tmp/hist_ctx_3.json"
        )

        with mock.patch("builtins.print"):
            resultado = manager.escolher_video_contextual("qualquer texto", duracao_alvo=6.0)

        self.assertEqual(resultado, "assets/videos/local.mp4")

    def test_nenhum_provider_com_candidato_retorna_none_sem_lancar(self):
        primario = FakeMediaProviderContextual(itens_padrao=[])
        fallback = FakeMediaProviderContextual(itens_padrao=[])
        manager = media_service.MediaManager(
            provider=primario, provider_fallback=fallback, arquivo_historico="/tmp/hist_ctx_4.json"
        )

        with mock.patch("builtins.print"):
            resultado = manager.escolher_video_contextual("qualquer texto", duracao_alvo=6.0)

        self.assertIsNone(resultado)  # nunca levanta — Fase 2, item 21: resiliência é absoluta

    def test_prefere_candidato_fora_do_excluir_quando_disponivel(self):
        item_ja_usado = _media_item("ja_usado.mp4")
        item_novo = _media_item("novo.mp4")
        # A ordem de retorno já reflete o score (o provider real ordena);
        # aqui simulamos o provider devolvendo o já-usado primeiro para
        # confirmar que o desempate por `excluir` reordena antes da validação.
        provider = FakeMediaProviderContextual(itens_padrao=[item_ja_usado, item_novo])
        manager = media_service.MediaManager(
            provider=provider, provider_fallback=None, arquivo_historico="/tmp/hist_ctx_5.json"
        )

        with mock.patch("builtins.print"):
            resultado = manager.escolher_video_contextual(
                "texto", duracao_alvo=6.0, excluir={"ja_usado.mp4"}
            )

        self.assertEqual(resultado, "novo.mp4")


if __name__ == "__main__":
    unittest.main()
