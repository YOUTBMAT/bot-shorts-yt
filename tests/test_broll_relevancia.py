import os
import tempfile
import unittest
from unittest import mock

from models.media import MediaItem
from services import media_service
from services.media import pexels_api

Provider = media_service.PexelsMediaProvider


def _video(vid):
    return {
        "id": vid, "duration": 20, "width": 1080, "height": 1920,
        "url": f"https://www.pexels.com/video/{vid}/", "user": {"name": "Ana", "url": "https://www.pexels.com/@ana"},
        "video_files": [{"width": 1920, "height": 1080, "link": "http://x/v.mp4", "file_type": "video/mp4"}],
    }


class BrollRelevanciaTest(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.pasta, True)
        self.p = Provider.__new__(Provider)
        self.p.cache_dir = self.pasta
        self.p.metadata_path = os.path.join(self.pasta, "metadata.json")
        self.p._metadata = {}
        self.p._fallbacks = []
        self.p._cache_busca_execucao = {}
        self.p._rejeitados_nesta_execucao = set()
        self.p._downloads_nesta_execucao = 0
        for patch in (mock.patch("builtins.print"), mock.patch.object(self.p, "_baixar_arquivo", return_value=True)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_query_generica_rejeitada_e_registra_fallback(self):
        with mock.patch.object(self.p, "_buscar", return_value=[_video(1)]):
            itens = self.p.listar_videos_contextual("palavra sem entidade conhecida", 5.0)
        self.assertEqual(itens, [])
        self.assertEqual(len(self.p._fallbacks), 1)
        self.assertIn("rejeitados_genericos", self.p._fallbacks[0]["motivo"])

    def _buscar_com_score(self, score):
        with mock.patch.object(self.p, "_buscar", return_value=[_video(2)]), mock.patch.object(
            pexels_api, "_pontuar_candidato_broll", return_value=score
        ):
            return self.p._buscar_com_fallback_de_queries(["saturn rings"], 5.0, set())

    def test_limiar_rejeita_abaixo_e_aceita_acima(self):
        self.assertEqual(self._buscar_com_score(media_service.BROLL_SCORE_MINIMO - 0.1), [])
        self.assertIn("abaixo_do_limiar", self.p.ultimo_motivo_rejeicao)
        itens = self._buscar_com_score(media_service.BROLL_SCORE_MINIMO)
        self.assertEqual(len(itens), 1)

    def test_proveniencia_gravada_no_metadata_e_no_item(self):
        itens = self._buscar_com_score(80)
        fonte = itens[0].fonte
        self.assertEqual(fonte["autor"], "Ana")
        self.assertEqual(fonte["licenca"], "Pexels License")
        self.assertEqual(fonte["url"], "https://www.pexels.com/video/2/")
        self.assertEqual(self.p._metadata["2"]["fonte"], fonte)
        self.assertEqual(self.p.proveniencia_de(itens[0].caminho), fonte)

    def test_manager_registra_fallback_no_historico(self):
        provider = mock.Mock()
        provider.listar_videos_contextual.return_value = []
        manager = media_service.MediaManager(provider=provider, arquivo_historico=os.path.join(self.pasta, "h.json"))
        self.assertIsNone(manager.escolher_video_contextual("trecho x", 5.0))
        self.assertEqual(manager._fallbacks[0]["trecho"], "trecho x")


if __name__ == "__main__":
    unittest.main()
