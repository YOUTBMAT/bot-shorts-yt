"""Testes: pexels_cache. Ver tests/README.md."""

import os
import tempfile
import time
import unittest
from unittest import mock

from tests._helpers import _media_item, media_service  # noqa: E402



class TestPexelsCacheFiles(unittest.TestCase):
    def test_analise_de_pretos_persiste_por_video_id_no_metadata(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho_video = os.path.join(pasta, "123.mp4")
            caminho_metadata = os.path.join(pasta, "metadata.json")
            with open(caminho_video, "wb") as arquivo:
                arquivo.write(b"video")

            provider = media_service.PexelsMediaProvider.__new__(media_service.PexelsMediaProvider)
            provider.cache_dir = pasta
            provider.metadata_path = caminho_metadata
            provider._metadata = {"123": {"caminho": caminho_video}}
            provider._fallbacks = []
            provider._analises_pretos = {}
            intervalos = [{"inicio_s": 1.0, "fim_s": 2.0, "duracao_s": 1.0}]
            provider.salvar_analise_pretos(caminho_video, 5.0, intervalos)

            recarregado = media_service.PexelsMediaProvider.__new__(media_service.PexelsMediaProvider)
            recarregado.cache_dir = pasta
            recarregado.metadata_path = caminho_metadata
            recarregado._metadata = recarregado._carregar_metadata()

            self.assertEqual(recarregado.obter_analise_pretos(caminho_video, 5.0), intervalos)

    def test_download_grava_em_blocos_em_vez_de_ler_o_video_inteiro(self):
        provider = media_service.PexelsMediaProvider.__new__(media_service.PexelsMediaProvider)
        resposta = mock.MagicMock()
        resposta.read.side_effect = [b"bloco-1", b"bloco-2", b""]
        resposta.__enter__.return_value = resposta
        resposta.__exit__.return_value = False

        with tempfile.TemporaryDirectory() as pasta:
            destino = os.path.join(pasta, "video.mp4")
            with mock.patch("services.media.pexels_api.urllib.request.urlopen", return_value=resposta):
                self.assertTrue(provider._baixar_arquivo("https://cdn/video.mp4", destino))

            with open(destino, "rb") as arquivo:
                self.assertEqual(arquivo.read(), b"bloco-1bloco-2")
        self.assertEqual(resposta.read.call_count, 3)

    def test_limpeza_remove_orfaos_sem_remover_arquivos_fora_do_cache(self):
        provider = media_service.PexelsMediaProvider.__new__(media_service.PexelsMediaProvider)
        with tempfile.TemporaryDirectory() as pasta:
            pasta_cache = os.path.join(pasta, "cache")
            os.makedirs(pasta_cache)
            expirado = os.path.join(pasta_cache, "expirado.mp4")
            orfao = os.path.join(pasta_cache, "orfao.mp4")
            temporario = os.path.join(pasta_cache, "metadata.json.tmp")
            externo = os.path.join(pasta, "nao-apagar.mp4")
            for caminho in (expirado, orfao, temporario, externo):
                with open(caminho, "wb") as arquivo:
                    arquivo.write(b"video")
            provider.cache_dir = pasta_cache
            provider.metadata_path = os.path.join(pasta_cache, "metadata.json")
            provider._metadata = {
                "expirado": {
                    "caminho": expirado,
                    "baixado_em": time.time() - (media_service.CACHE_TTL_HOURS + 1) * 3600,
                },
                "externo": {"caminho": externo, "baixado_em": time.time()},
            }

            provider.limpar_cache_expirado()

            self.assertFalse(os.path.exists(expirado))
            self.assertFalse(os.path.exists(orfao))
            self.assertFalse(os.path.exists(temporario))
            self.assertTrue(os.path.exists(externo))
            self.assertEqual(provider._metadata, {})




# ===========================================================================
# 24. Correção B/C (Fase 2.1.1) — orçamento residual em listar_videos() e
#     pool de reserva lazy em _montar_fundo_multiplo()/escolher_fundo_e_criar_video().
#
#     Objetivo: o B-roll contextual por trecho (_buscar_com_fallback_de_queries,
#     já coberto acima) deve ter prioridade sobre a pré-busca genérica de
#     `escolher_videos()`/`listar_videos()` no consumo do teto GLOBAL
#     `PEXELS_MAX_DOWNLOADS`. Nenhuma mudança em scoring, queries, cache ou
#     filtros — só em QUANDO a pré-busca roda e QUANTO ela pode gastar.
# ===========================================================================
class TestListarVideosOrcamentoResidual(unittest.TestCase):
    def setUp(self):
        self.provider = media_service.PexelsMediaProvider.__new__(media_service.PexelsMediaProvider)
        self.provider.api_key = "chave-de-teste"
        self.provider.cache_dir = "/tmp/cache_teste_orcamento_residual"
        self.provider.metadata_path = "/tmp/cache_teste_orcamento_residual/metadata.json"
        self.provider._metadata = {}
        self.provider._rejeitados_nesta_execucao = set()
        self.provider._cache_busca_execucao = {}
        self.provider._downloads_nesta_execucao = 0

    def _video(self, video_id, duration=12, width=1920, height=1080):
        return {
            "id": video_id,
            "duration": duration,
            "width": width,
            "height": height,
            "video_files": [
                {"width": width, "height": height, "fps": 30, "link": f"https://cdn/{video_id}.mp4"}
            ],
        }

    def test_baixa_ate_o_orcamento_residual_mesmo_com_mais_candidatos_disponiveis(self):
        # Só há orçamento residual de 2 downloads, apesar do teto global maior.
        self.provider._downloads_nesta_execucao = media_service.PEXELS_MAX_DOWNLOADS - 2
        videos = [self._video(i) for i in range(1, 6)]  # 5 candidatos válidos disponíveis

        with mock.patch.object(self.provider, "_buscar", return_value=videos), mock.patch.object(
            self.provider, "_baixar_arquivo", return_value=True
        ), mock.patch.object(self.provider, "_salvar_metadata"), mock.patch("builtins.print"):
            resultado = self.provider.listar_videos(contexto="roteiro qualquer")

        self.assertEqual(len(resultado), 2)  # não 5, respeitou o orçamento residual
        self.assertEqual(self.provider._downloads_nesta_execucao, media_service.PEXELS_MAX_DOWNLOADS)

    def test_orcamento_zerado_nao_consulta_a_api(self):
        self.provider._downloads_nesta_execucao = media_service.PEXELS_MAX_DOWNLOADS  # já no teto global

        with mock.patch.object(self.provider, "_buscar") as mock_buscar, mock.patch("builtins.print"):
            resultado = self.provider.listar_videos(contexto="roteiro qualquer")

        mock_buscar.assert_not_called()  # nem tenta: não há orçamento pra baixar nada mesmo
        self.assertEqual(resultado, [])
        self.assertEqual(
            self.provider._downloads_nesta_execucao, media_service.PEXELS_MAX_DOWNLOADS
        )  # não regride nem ultrapassa

    def test_cache_ja_suficiente_nao_consulta_a_api_nem_gasta_orcamento(self):
        itens_em_cache = [_media_item(f"cache{i}.mp4") for i in range(media_service.PEXELS_MIN_DOWNLOADS_DESEJADOS)]
        with mock.patch.object(
            self.provider, "_videos_em_cache_validos", return_value=itens_em_cache
        ), mock.patch.object(self.provider, "_buscar") as mock_buscar, mock.patch("builtins.print"):
            resultado = self.provider.listar_videos(contexto="roteiro qualquer")

        mock_buscar.assert_not_called()
        self.assertEqual(resultado, itens_em_cache)
        self.assertEqual(self.provider._downloads_nesta_execucao, 0)

    def test_cache_hits_nao_consomem_orcamento_mesmo_misturados_com_novos(self):
        # 1 já em cache (grátis) + candidatos novos, com orçamento residual = 2
        self.provider._downloads_nesta_execucao = media_service.PEXELS_MAX_DOWNLOADS - 2
        self.provider._metadata = {
            "9": {"caminho": "/tmp/cache_teste_orcamento_residual/9.mp4", "baixado_em": time.time(), "query": "x"}
        }
        with mock.patch.object(
            self.provider, "_videos_em_cache_validos", return_value=[_media_item("9.mp4")]
        ), mock.patch.object(
            self.provider, "_buscar", return_value=[self._video(1), self._video(2), self._video(3)]
        ), mock.patch.object(self.provider, "_baixar_arquivo", return_value=True), mock.patch.object(
            self.provider, "_salvar_metadata"
        ), mock.patch(
            "builtins.print"
        ):
            resultado = self.provider.listar_videos(contexto="roteiro qualquer")

        # 1 do cache (grátis) + no máximo 2 novos (orçamento residual) = 3
        self.assertEqual(len(resultado), 3)
        self.assertEqual(self.provider._downloads_nesta_execucao, media_service.PEXELS_MAX_DOWNLOADS)


if __name__ == "__main__":
    unittest.main()
