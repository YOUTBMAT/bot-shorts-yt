import unittest

from services import youtube_service as yt

PEXELS_LINK = "Vídeos fornecidos por Pexels: https://www.pexels.com"


def _pexels(autor: str) -> dict:
    return {"fonte": "Pexels", "id": "1", "url": "https://www.pexels.com/video/1/", "autor": autor}


class TestCreditoPexels(unittest.TestCase):
    def test_sem_midias_nao_acrescenta_nada(self):
        base = yt.YOUTUBE_DESCRICAO_TEMPLATE.format(roteiro="oi")
        self.assertEqual(yt.montar_descricao("oi", None), base)
        self.assertEqual(yt.montar_descricao("oi", [{"fonte": "local", "caminho": "a.mp4"}]), base)

    def test_autores_pexels_deduplicados_com_link(self):
        midias = [_pexels("Ana"), _pexels("Bob"), _pexels("Ana")]
        descricao = yt.montar_descricao("oi", midias)
        self.assertTrue(descricao.endswith("Vídeos: Ana (Pexels)\nVídeos: Bob (Pexels)\n" + PEXELS_LINK))
        self.assertEqual(descricao.count("Vídeos: Ana"), 1)

    def test_local_misturado_nao_gera_autor(self):
        descricao = yt.montar_descricao("oi", [{"fonte": "local", "caminho": "a.mp4"}, _pexels("Ana")])
        self.assertIn("Vídeos: Ana (Pexels)", descricao)
        self.assertNotIn("local", descricao)

    def test_pexels_sem_autor_mantem_so_o_link(self):
        descricao = yt.montar_descricao("oi", [_pexels(None)])
        self.assertTrue(descricao.endswith("\n\n" + PEXELS_LINK))

    def test_corta_autores_para_caber_em_5000(self):
        midias = [_pexels(f"Autor{i:04d}" + "x" * 80) for i in range(200)]
        descricao = yt.montar_descricao("roteiro " * 10, midias)
        self.assertLessEqual(len(descricao), yt.YOUTUBE_DESCRICAO_MAX)
        self.assertTrue(descricao.endswith(PEXELS_LINK))
        self.assertIn("Vídeos: Autor0000", descricao)
        self.assertNotIn("Autor0199", descricao)


if __name__ == "__main__":
    unittest.main()
