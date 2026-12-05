import os
import unittest
from unittest import mock

from services import qa_audiovisual as qa

NOMES = ["QA_DURACAO_MIN", "QA_DURACAO_MAX", "QA_FPS_MIN", "QA_FPS_MAX",
         "QA_PRETO_MAX_S", "QA_PRETO_MAX_FRACAO", "QA_SILENCIO_MAX_S"]
LOGGER = "services.qa_audiovisual"


def _ambiente(**valores):
    """Zera as variáveis QA_* (vazio = padrão) e aplica `valores`."""
    base = {nome: "" for nome in NOMES}
    base.update(valores)
    return mock.patch.dict(os.environ, base)


def _info(fps="30/1", duracao="30"):
    return {
        "streams": [
            {"codec_type": "video", "codec_name": "h264", "avg_frame_rate": fps},
            {"codec_type": "audio", "codec_name": "aac"},
        ],
        "format": {"duration": duracao},
    }


class TestFloatEnv(unittest.TestCase):
    def test_ausente_ou_vazio_usa_padrao(self):
        with _ambiente():
            self.assertEqual(qa._float_env("QA_PRETO_MAX_S", 1.0), 1.0)

    def test_valor_valido_e_lido(self):
        with _ambiente(QA_PRETO_MAX_S="3.5"):
            self.assertEqual(qa._float_env("QA_PRETO_MAX_S", 1.0), 3.5)

    def test_invalido_usa_padrao_com_aviso(self):
        for ruim in ["abc", "-1", "nan", "inf"]:
            with self.subTest(valor=ruim), _ambiente(QA_PRETO_MAX_S=ruim):
                with self.assertLogs(LOGGER, level="WARNING"):
                    self.assertEqual(qa._float_env("QA_PRETO_MAX_S", 1.0), 1.0)

    def test_acima_do_maximo_usa_padrao(self):
        with _ambiente(QA_PRETO_MAX_FRACAO="1.5"), self.assertLogs(LOGGER, level="WARNING"):
            self.assertEqual(qa._float_env("QA_PRETO_MAX_FRACAO", 0.10, maximo=1.0), 0.10)


class TestFaixaEnv(unittest.TestCase):
    def test_minimo_maior_que_maximo_usa_padrao_inteiro(self):
        with _ambiente(QA_FPS_MIN="60", QA_FPS_MAX="24"), self.assertLogs(LOGGER, level="WARNING"):
            self.assertEqual(qa._faixa_env("QA_FPS_MIN", "QA_FPS_MAX", (24.0, 60.0)), (24.0, 60.0))

    def test_faixa_valida(self):
        with _ambiente(QA_FPS_MIN="30", QA_FPS_MAX="50"):
            self.assertEqual(qa._faixa_env("QA_FPS_MIN", "QA_FPS_MAX", (24.0, 60.0)), (30.0, 50.0))


class TestLimitesEmTempoDeChamada(unittest.TestCase):
    def test_duracao_alvo_muda_com_ambiente(self):
        with _ambiente():
            self.assertEqual(qa.checar_duracao(10)[1], ["duração 10.0s fora do alvo 15-60s"])
        with _ambiente(QA_DURACAO_MIN="5", QA_DURACAO_MAX="20"):
            self.assertEqual(qa.checar_duracao(10), ([], []))
            self.assertTrue(qa.checar_duracao(25)[1])

    def test_fps_muda_com_ambiente(self):
        with _ambiente():
            self.assertEqual(qa._checar_streams(_info(fps="30/1"))[0], [])
        with _ambiente(QA_FPS_MIN="31"):
            self.assertTrue(qa._checar_streams(_info(fps="30/1"))[0])
        with _ambiente(QA_FPS_MAX="29"):
            self.assertTrue(qa._checar_streams(_info(fps="30/1"))[0])

    def test_duracao_erro_continua_fixa(self):
        with _ambiente(QA_DURACAO_MAX="300"):
            self.assertTrue(qa.checar_duracao(200)[0])


if __name__ == "__main__":
    unittest.main()
