import asyncio
import os
import tempfile
import unittest
from unittest import mock

from services import tts_service as tts


class FakeComm:
    def __init__(self, falhas=0, conteudo=b"audio"):
        self.falhas, self.conteudo, self.chamadas, self.voz = falhas, conteudo, 0, None

    def __call__(self, texto, voz):
        self.voz = voz
        return self

    async def save(self, caminho):
        self.chamadas += 1
        if self.chamadas <= self.falhas:
            raise ConnectionError("rede")
        if self.conteudo is not None:
            with open(caminho, "wb") as f:
                f.write(self.conteudo)


class TtsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "a.mp3")
        p = mock.patch.object(tts.asyncio, "sleep", mock.AsyncMock())
        self.sleep = p.start()
        self.addCleanup(p.stop)

    def _run(self, fake, **kw):
        with mock.patch.object(tts.edge_tts, "Communicate", fake):
            return asyncio.run(tts.gerar_audio_edge_tts("ola", self.path, **kw))

    def test_sucesso_voz_padrao(self):
        f = FakeComm()
        with mock.patch.dict(os.environ, {"TTS_VOICE": ""}):
            self.assertTrue(self._run(f))
        self.assertEqual(f.voz, tts.VOZ_PADRAO)

    def test_voz_via_env(self):
        f = FakeComm()
        with mock.patch.dict(os.environ, {"TTS_VOICE": "pt-BR-FranciscaNeural"}):
            self._run(f)
        self.assertEqual(f.voz, "pt-BR-FranciscaNeural")

    def test_retry_recupera_falha_de_rede(self):
        f = FakeComm(falhas=2)
        self.assertTrue(self._run(f))
        self.assertEqual(f.chamadas, 3)

    def test_falha_persistente(self):
        f = FakeComm(falhas=99)
        with mock.patch.dict(os.environ, {"TTS_VOICES_FALLBACK": ""}):
            self.assertFalse(self._run(f))
        self.assertEqual(f.chamadas, tts.TTS_TENTATIVAS)

    def test_arquivo_vazio_ou_inexistente(self):
        self.assertFalse(self._run(FakeComm(conteudo=b"")))
        self.assertFalse(self._run(FakeComm(conteudo=None)))

    def test_texto_vazio(self):
        with mock.patch.object(tts.edge_tts, "Communicate") as c:
            self.assertFalse(asyncio.run(tts.gerar_audio_edge_tts("  ", self.path)))
            c.assert_not_called()


if __name__ == "__main__":
    unittest.main()
