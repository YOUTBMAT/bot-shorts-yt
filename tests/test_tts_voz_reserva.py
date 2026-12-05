import asyncio
import os
import tempfile
import unittest
from unittest import mock

from services import tts_service as tts


class VozFalhaAte:
    """Communicate falso: falha as primeiras `falhas_por_voz[voz]` chamadas de cada voz."""

    def __init__(self, falhas_por_voz):
        self.falhas_por_voz = falhas_por_voz
        self.vozes_usadas = []

    def __call__(self, texto, voz):
        self.vozes_usadas.append(voz)
        return _Envio(self, voz)


class _Envio:
    def __init__(self, fake, voz):
        self.fake, self.voz = fake, voz

    async def save(self, caminho):
        falhas = self.fake.falhas_por_voz.get(self.voz, 0)
        ja_usadas = self.fake.vozes_usadas.count(self.voz)
        if ja_usadas <= falhas:
            raise ConnectionError("rede")
        with open(caminho, "wb") as f:
            f.write(b"audio")


class VozReservaTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "a.mp3")
        p = mock.patch.object(tts.asyncio, "sleep", mock.AsyncMock())
        self.sleep = p.start()
        self.addCleanup(p.stop)
        env = mock.patch.dict(os.environ, {"TTS_VOICE": "", "TTS_VOICES_FALLBACK": ""})
        env.start()
        self.addCleanup(env.stop)

    def _run(self, fake, texto="ola"):
        with mock.patch.object(tts.edge_tts, "Communicate", fake):
            return asyncio.run(tts.gerar_audio_edge_tts(texto, self.path))

    def test_principal_falha_reserva_funciona(self):
        fake = VozFalhaAte({tts.VOZ_PADRAO: 99, "pt-BR-FranciscaNeural": 0})
        with mock.patch.dict(os.environ, {"TTS_VOICES_FALLBACK": "pt-BR-FranciscaNeural"}):
            self.assertTrue(self._run(fake))
        self.assertEqual(fake.vozes_usadas.count(tts.VOZ_PADRAO), tts.TTS_TENTATIVAS)
        self.assertEqual(fake.vozes_usadas[-1], "pt-BR-FranciscaNeural")

    def test_todas_as_vozes_falham_retorna_false(self):
        fake = VozFalhaAte({tts.VOZ_PADRAO: 99, "pt-BR-FranciscaNeural": 99, "pt-BR-ThalitaNeural": 99})
        with mock.patch.dict(os.environ, {"TTS_VOICES_FALLBACK": "pt-BR-FranciscaNeural,pt-BR-ThalitaNeural"}):
            self.assertFalse(self._run(fake))
        self.assertEqual(len(fake.vozes_usadas), 3 * tts.TTS_TENTATIVAS)

    def test_voz_principal_ok_nao_usa_reserva(self):
        fake = VozFalhaAte({})
        self.assertTrue(self._run(fake))
        self.assertEqual(set(fake.vozes_usadas), {tts.VOZ_PADRAO})

    def test_reserva_padrao_quando_env_ausente(self):
        fake = VozFalhaAte({tts.VOZ_PADRAO: 99})
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TTS_VOICES_FALLBACK", None)
            self.assertTrue(self._run(fake))
        self.assertEqual(fake.vozes_usadas[-1], tts.VOZES_RESERVA_PADRAO)

    def test_env_vazio_desliga_reserva(self):
        fake = VozFalhaAte({tts.VOZ_PADRAO: 99})
        self.assertFalse(self._run(fake))
        self.assertEqual(len(fake.vozes_usadas), tts.TTS_TENTATIVAS)

    def test_reserva_igual_a_principal_nao_repete(self):
        fake = VozFalhaAte({tts.VOZ_PADRAO: 99})
        with mock.patch.dict(os.environ, {"TTS_VOICES_FALLBACK": tts.VOZ_PADRAO}):
            self.assertFalse(self._run(fake))
        self.assertEqual(len(fake.vozes_usadas), tts.TTS_TENTATIVAS)


if __name__ == "__main__":
    unittest.main()
