import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from models.media import ArquivoEstadoInvalidoError
from services import editorial as ed
from services import script_service as ss

FRASE = "O polvo possui três corações e sangue azul que circula pelo corpo inteiro."
ROTEIRO = " ".join([FRASE] * 5)  # ~375 chars ~ 25s
FONTE = {"nome": "NatGeo", "url": "https://nationalgeographic.com/polvo"}
ALEG = [{"texto": "Polvos têm três corações", "fonte": FONTE}]


def _resp(obj):
    return SimpleNamespace(text=json.dumps(obj))


def _gen(titulo="O polvo tem três corações", roteiro=None, alegacoes=ALEG):
    # roteiro precisa ter 50-100 palavras (validação existente)
    roteiro = roteiro or " ".join(
        ["O polvo possui três corações e sangue azul que circula pelo corpo."] * 6
    )
    return {"titulo": titulo, "roteiro": roteiro, "alegacoes": alegacoes}


REV_OK = {"avaliacoes": [{"indice": 0, "veredito": "suportada"}]}
REV_DUV = {"avaliacoes": [{"indice": 0, "veredito": "duvidosa"}]}


class PuraTest(unittest.TestCase):
    def test_similaridade(self):
        self.assertEqual(ed.similaridade("a b c", "a b c"), 1.0)
        self.assertEqual(ed.similaridade("a b", "c d"), 0.0)
        self.assertEqual(ed.similaridade("", "x"), 0.0)

    def test_novidade(self):
        hist = [{"titulo": "T", "roteiro": ROTEIRO, "hash": ed.hash_roteiro(ROTEIRO)}]
        self.assertTrue(ed.problemas_novidade(ROTEIRO, hist))
        self.assertTrue(ed.problemas_novidade(ROTEIRO + " extra", hist))  # similar
        self.assertEqual(ed.problemas_novidade("baleias cantam em frequências graves no mar profundo", hist), [])

    def test_novidade_so_olha_ultimos_n(self):
        velho = {"titulo": "T", "roteiro": ROTEIRO, "hash": "x"}
        novos = [{"titulo": "n", "roteiro": f"zzz{i}", "hash": str(i)} for i in range(ed.HISTORICO_JANELA)]
        self.assertEqual(ed.problemas_novidade(ROTEIRO, [velho] + novos), [])

    def test_duracao_e_ritmo(self):
        self.assertEqual(ed.problemas_qualidade("polvo corações", ROTEIRO), [])
        self.assertTrue(any("duração" in m for m in ed.problemas_qualidade("polvo", "Polvo curto.")))
        longa = "polvo " + " ".join(["palavra"] * 30) + "."
        self.assertTrue(any("frase" in m for m in ed.problemas_qualidade("polvo", longa * 3)))

    def test_titulo_coerente(self):
        self.assertTrue(ed.titulo_coerente("A NASA descobriu isso", "Cientistas descobriram algo"))
        self.assertFalse(ed.titulo_coerente("Vulcões gigantes", ROTEIRO))
        self.assertTrue(ed.titulo_coerente("Isso é tudo", ROTEIRO))  # sem palavra-chave útil

    def test_alegacoes(self):
        self.assertEqual(ed.normalizar_alegacoes([])  , [])
        self.assertEqual(ed.normalizar_alegacoes(ALEG)[0]["fonte_url"], FONTE["url"])
        for ruim in (None, ["x"], [{"texto": "a"}], [{"texto": "a", "fonte": {"nome": "n", "url": "ftp://x"}}]):
            with self.assertRaises(ValueError):
                ed.normalizar_alegacoes(ruim)

    def test_revisao(self):
        al = ed.normalizar_alegacoes(ALEG)
        self.assertEqual(ed.alegacoes_reprovadas(al, REV_OK), [])
        self.assertTrue(ed.alegacoes_reprovadas(al, REV_DUV))
        self.assertTrue(ed.alegacoes_reprovadas(al, {}))  # sem veredito = duvidosa

    def test_historico_atomico(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "h.json")
            self.assertEqual(ed.carregar_historico(p), [])
            ed.registrar_historico(p, "T", ROTEIRO)
            ed.registrar_historico(p, "T2", "outro")
            h = ed.carregar_historico(p)
            self.assertEqual([i["titulo"] for i in h], ["T", "T2"])
            self.assertEqual(h[0]["hash"], ed.hash_roteiro(ROTEIRO))
            self.assertFalse(os.path.exists(p + ".tmp"))
            with open(p, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["versao"], ed.VERSAO_HISTORICO)

    def test_historico_corrompido_nao_e_sobrescrito(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "h.json")
            with open(p, "w") as f:
                f.write("{lixo")
            with self.assertRaises(ArquivoEstadoInvalidoError):
                ed.carregar_historico(p)
            with self.assertRaises(ArquivoEstadoInvalidoError):
                ed.registrar_historico(p, "T", ROTEIRO)
            with open(p) as f:
                self.assertEqual(f.read(), "{lixo")

    def test_historico_lista_antiga_e_migrada(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "h.json")
            with open(p, "w") as f:
                json.dump([{"titulo": "Velho", "roteiro": "x", "hash": "h"}], f)
            ed.registrar_historico(p, "Novo", ROTEIRO)
            self.assertEqual([i["titulo"] for i in ed.carregar_historico(p)], ["Velho", "Novo"])
            with open(p) as f:
                self.assertIsInstance(json.load(f), dict)


@mock.patch.dict(os.environ, {"GEMINI_API_KEY": "k", "GEMINI_MODELS": "m1"})
@mock.patch.object(ss.time, "sleep")
class IntegracaoTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.hist = os.path.join(self.d.name, "h.json")
        self.meta = os.path.join(self.d.name, "m.json")
        for nome, p in (("HISTORICO_PATH", self.hist), ("META_PATH", self.meta)):
            patcher = mock.patch.object(ss, nome, p)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _run(self, *respostas):
        client = mock.Mock()
        client.models.generate_content.side_effect = list(respostas)
        with mock.patch.object(ss.genai, "Client", return_value=client):
            return ss.gerar_roteiro_gemini(), client

    def test_aprovado_grava_fontes_mas_nao_historico(self, sleep):
        (res, client) = self._run(_resp(_gen()), _resp(REV_OK))
        self.assertEqual(res[0], "O polvo tem três corações")
        with open(self.meta, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["fontes"][0]["fonte_url"], FONTE["url"])
        self.assertFalse(os.path.exists(self.hist))
        self.assertEqual(client.models.generate_content.call_count, 2)

    def test_alegacao_duvidosa_rejeita_e_regenera(self, sleep):
        (res, client) = self._run(_resp(_gen()), _resp(REV_DUV), _resp(_gen("Outro polvo coração")), _resp(REV_OK))
        self.assertEqual(res[0], "Outro polvo coração")
        self.assertEqual(client.models.generate_content.call_count, 4)

    def test_sem_fonte_rejeita_sem_chamar_revisao(self, sleep):
        sem = [{"texto": "x", "fonte": {"nome": "", "url": ""}}]
        (res, client) = self._run(_resp(_gen(alegacoes=sem)), _resp(_gen()), _resp(REV_OK))
        self.assertEqual(client.models.generate_content.call_count, 3)

    def test_repetido_do_historico_rejeita_ate_o_limite(self, sleep):
        ed.registrar_historico(self.hist, "Antigo", _gen()["roteiro"])
        client = mock.Mock()
        client.models.generate_content.side_effect = [_resp(_gen())] * ss.MAX_RETRIES
        with mock.patch.object(ss.genai, "Client", return_value=client):
            with self.assertRaises(RuntimeError):
                ss.gerar_roteiro_gemini()
        self.assertEqual(client.models.generate_content.call_count, ss.MAX_RETRIES)


if __name__ == "__main__":
    unittest.main()
