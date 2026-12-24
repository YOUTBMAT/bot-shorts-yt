import unittest
from types import SimpleNamespace
from unittest import mock

from services.video.composicao import _cena_com_maior_sobreposicao
from services.video.transcricao import _mapear_cenas_a_trechos
from tests._helpers import _palavra, media_service


class SceneAlignmentTest(unittest.TestCase):
    def test_alinha_cenas_monotonicamente_a_tokens_whisper(self):
        palavras = [
            _palavra("A", 0.0, 0.4, 0),
            _palavra("galáxia", 0.4, 0.9, 1),
            _palavra("gira.", 0.9, 1.3, 2),
            _palavra("Planetas", 1.5, 2.0, 3),
            _palavra("orbitam", 2.0, 2.5, 4),
            _palavra("estrelas.", 2.5, 3.0, 5),
        ]
        cenas = [
            {"narracao": "A galáxia gira!", "consultas_visuais_en": ["galaxy", "space"]},
            {"narracao": "Planetas orbitam estrelas.", "consultas_visuais_en": ["planet", "stars"]},
        ]

        trechos = _mapear_cenas_a_trechos(cenas, palavras)

        self.assertEqual([trecho["metodo"] for trecho in trechos], ["whisper_match", "whisper_match"])
        self.assertEqual(
            [(trecho["inicio_s"], trecho["fim_s"]) for trecho in trechos],
            [(0.0, 1.3), (1.5, 3.0)],
        )

    def test_fallback_proporcional_preserva_consulta_por_cena(self):
        palavras = [
            _palavra("uma", 0.0, 1.0, 0),
            _palavra("frase", 1.0, 2.0, 1),
            _palavra("sem", 2.0, 3.0, 2),
            _palavra("match", 3.0, 4.0, 3),
            _palavra("whisper", 4.0, 5.0, 4),
            _palavra("para", 5.0, 6.0, 5),
            _palavra("teste", 6.0, 7.0, 6),
            _palavra("fallback", 7.0, 8.0, 7),
        ]
        cenas = [
            {"narracao": "xx", "consultas_visuais_en": ["tiny scene", "close-up"]},
            {"narracao": "yyyyyyyy", "consultas_visuais_en": []},
        ]

        trechos = _mapear_cenas_a_trechos(cenas, palavras)

        self.assertEqual([trecho["metodo"] for trecho in trechos], ["proporcional", "proporcional"])
        self.assertEqual(
            [(trecho["inicio_s"], trecho["fim_s"]) for trecho in trechos],
            [(0.0, 2.0), (2.0, 8.0)],
        )
        self.assertEqual(
            _cena_com_maior_sobreposicao((0.2, 1.8), trechos)["consultas_visuais_en"],
            ["tiny scene", "close-up"],
        )
        self.assertEqual(
            _cena_com_maior_sobreposicao((2.2, 3.8), trechos)["consultas_visuais_en"],
            [],
        )
        self.assertEqual(
            _cena_com_maior_sobreposicao((8.5, 9.5), trechos)["consultas_visuais_en"],
            [],
        )


class PexelsSceneQueryTest(unittest.TestCase):
    def setUp(self):
        self.provider = media_service.PexelsMediaProvider.__new__(
            media_service.PexelsMediaProvider
        )
        self.provider._gerar_queries_visuais = mock.Mock(
            return_value=["dictionary one", "dictionary two", "dictionary three", "dictionary four"]
        )
        self.provider._buscar_com_fallback_de_queries = mock.Mock(
            return_value=[SimpleNamespace(caminho="candidate.mp4", categoria="test")]
        )

    def test_consultas_de_cena_sao_primarias_e_dicionario_cai_no_orcamento_restante(self):
        self.provider.listar_videos_contextual(
            "texto da cena",
            6.0,
            consultas_visuais_en=["scene query one", "scene query two"],
        )

        queries, _duracao, _evitar = self.provider._buscar_com_fallback_de_queries.call_args.args
        origens = self.provider._buscar_com_fallback_de_queries.call_args.kwargs["origens"]
        self.assertEqual(
            queries,
            ["scene query one", "scene query two", "dictionary one", "dictionary two"],
        )
        self.assertEqual(origens, ["cena", "cena", "dicionario", "dicionario"])
        self.assertLessEqual(len(queries), media_service.BROLL_MAX_QUERIES_POR_TRECHO)

    def test_queries_de_cena_invalidas_usam_apenas_o_dicionario_naquela_cena(self):
        self.provider.listar_videos_contextual(
            "texto da cena", 6.0, consultas_visuais_en=["scene query only"]
        )

        queries, _duracao, _evitar = self.provider._buscar_com_fallback_de_queries.call_args.args
        origens = self.provider._buscar_com_fallback_de_queries.call_args.kwargs["origens"]
        self.assertEqual(queries, [
            "dictionary one",
            "dictionary two",
            "dictionary three",
            "dictionary four",
        ])
        self.assertEqual(origens, ["dicionario"] * 4)

    def test_contabiliza_origem_de_cada_query_processada(self):
        provider = media_service.PexelsMediaProvider.__new__(
            media_service.PexelsMediaProvider
        )
        provider.scene_query_searches = 0
        provider.dictionary_fallback_searches = 0
        provider.fallback_landscape_searches = 0
        provider._rejeitados_nesta_execucao = set()
        provider._buscar_cacheado = mock.Mock(return_value=[])

        provider._buscar_com_fallback_de_queries(
            ["scene query", "dictionary query"],
            6.0,
            set(),
            origens=["cena", "dicionario"],
        )

        self.assertEqual(provider.scene_query_searches, 1)
        self.assertEqual(provider.dictionary_fallback_searches, 1)


if __name__ == "__main__":
    unittest.main()
