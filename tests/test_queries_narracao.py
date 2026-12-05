import unittest
from unittest import mock

from services.media.queries import PexelsQueriesMixin, _formas_base

FRASES = {
    "O capacete foi inventado para proteger os mineiros": "helmet",
    "Procrastinar é uma reação do cérebro ao estresse": "brain",
    "Os polvos têm três corações": "octopus",
    "A Lua influencia as marés": "moon",
    "Os ossos do esqueleto humano": "skeleton",
    "Os dinossauros viviam em florestas": "dinosaur",
}


class QueriesNarracaoTest(unittest.TestCase):
    def setUp(self):
        self.gerador = PexelsQueriesMixin()

    def test_frases_reais_geram_query_especifica(self):
        for frase, termo in FRASES.items():
            with self.subTest(frase=frase), mock.patch("builtins.print") as saida:
                queries = self.gerador._gerar_queries_visuais(frase)
                self.assertTrue(any(termo in q for q in queries), queries)
                self.assertFalse(any("FALLBACK" in str(c) for c in saida.call_args_list))

    def test_plural_acento_e_feminino(self):
        self.assertIn("octopus underwater", self.gerador._gerar_queries_visuais("polvos"))
        self.assertIn("human heart", self.gerador._gerar_queries_visuais("corações"))
        self.assertIn("miners underground", self.gerador._gerar_queries_visuais("mineiras"))
        self.assertIn("octopus underwater", self.gerador._gerar_queries_visuais("POLVO"))
        self.assertIn("polvos", _formas_base("polvos")[0:1])

    def test_contexto_do_roteiro_quando_trecho_nao_rende(self):
        with mock.patch("builtins.print"):
            sem = self.gerador._gerar_queries_visuais("e foi assim que tudo comecou")
            com = self.gerador._gerar_queries_visuais(
                "e foi assim que tudo comecou", contexto="Os polvos são polvos curiosos"
            )
        self.assertIn("nature landscape", sem)
        self.assertIn("octopus underwater", com)

    def test_trecho_vazio_de_conteudo_cai_no_generico(self):
        with mock.patch("builtins.print"):
            self.assertIn("nature landscape", self.gerador._gerar_queries_visuais("e foi assim"))


if __name__ == "__main__":
    unittest.main()
