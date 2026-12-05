"""Render real (sem Gemini/Pexels/YouTube): legenda com acentos via Pillow + áudio senoidal."""
import os
import shutil
import sys
import tempfile
import unittest
import wave

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from moviepy.editor import AudioFileClip, ColorClip, CompositeVideoClip  # noqa: E402

from services import video_service as vs  # noqa: E402

for _s in (sys.stdout, sys.stderr):  # consoles cp1252 do Windows quebram nos emojis dos logs
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(errors="replace")


class RenderRealTest(unittest.TestCase):
    def setUp(self):
        try:
            from moviepy.config import get_setting
            ok = shutil.which(get_setting("FFMPEG_BINARY")) or os.path.isfile(get_setting("FFMPEG_BINARY"))
        except Exception:
            ok = shutil.which("ffmpeg")
        if not ok:
            self.skipTest("ffmpeg indisponível")
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _wav_senoidal(self, dur):
        caminho = os.path.join(self.tmp, "tom.wav")
        taxa = 44100
        t = np.arange(int(taxa * dur)) / taxa
        pcm = (np.sin(2 * np.pi * 440 * t) * 0.3 * 32767).astype("<i2")
        with wave.open(caminho, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(taxa)
            w.writeframes(pcm.tobytes())
        return caminho

    def test_tile_com_acentos_tem_pixels(self):
        vs._resetar_cache_legendas()
        for estilo in ("normal", "ativa"):
            rgb, alpha = vs._obter_tile_palavra("Ação,", estilo)
            self.assertEqual(rgb.shape[:2], alpha.shape)
            self.assertGreater(float(alpha.max()), 0.5)

    def test_render_e_validacao(self):
        dur = 2.0
        vs._resetar_cache_legendas()
        palavras = [
            vs.PalavraLegenda("Ação,", 0.0, 0.6, 0.6, 0),
            vs.PalavraLegenda("é", 0.6, 1.0, 0.4, 1),
            vs.PalavraLegenda("você?", 1.0, 2.0, 1.0, 2),
        ]
        legendas = vs._criar_clips_de_legenda([palavras], vs.VIDEO_WIDTH, vs.VIDEO_HEIGHT)
        fundo = ColorClip((vs.VIDEO_WIDTH, vs.VIDEO_HEIGHT), color=(20, 40, 90), duration=dur)
        audio = AudioFileClip(self._wav_senoidal(dur))
        video = CompositeVideoClip([fundo] + legendas, size=(vs.VIDEO_WIDTH, vs.VIDEO_HEIGHT)).set_duration(dur)
        video = video.set_audio(audio)
        saida = os.path.join(self.tmp, "saida.mp4")
        try:
            video.write_videofile(saida, fps=24, codec="libx264", audio_codec="aac",
                                  preset="ultrafast", logger=None, threads=2)
        finally:
            video.close()
            audio.close()
        self.assertTrue(vs.validar_video_final(saida))

    def test_validacao_rejeita_inexistente(self):
        self.assertFalse(vs.validar_video_final(os.path.join(self.tmp, "nao_existe.mp4")))


if __name__ == "__main__":
    unittest.main()
