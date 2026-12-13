import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock

from services import qa_audiovisual as qa
from services.video.audio import normalizar_loudness_arquivo


def _gerar(destino, preto_ate=0.0, silencio=False, volume="0.3"):
    vf = "format=yuv420p"
    if preto_ate:
        vf = f"drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='lt(t,{preto_ate})',format=yuv420p"
    audio = "anullsrc=r=44100:cl=stereo" if silencio else "sine=frequency=440:sample_rate=44100"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=270x480:rate=30:duration=3",
         "-f", "lavfi", "-i", audio, "-t", "3", "-vf", vf, "-af", f"volume={volume}",
         "-c:v", "libx264", "-c:a", "aac", "-shortest", destino],
        check=True, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )


class TestPuras(unittest.TestCase):
    def test_safe_area(self):
        self.assertEqual(qa.verificar_safe_area(1080, 1920, 100, 1000, 880, 200), [])
        self.assertTrue(qa.verificar_safe_area(1080, 1920, 100, 1600, 880, 200))  # base
        self.assertTrue(qa.verificar_safe_area(1080, 1920, 100, 100, 880, 200))  # topo
        self.assertTrue(qa.verificar_safe_area(1080, 1920, 20, 1000, 1040, 200))  # lado

    def test_sincronia(self):
        self.assertEqual(qa.verificar_sincronia([(0, 1), (1, 2.5)], 3), [])
        self.assertTrue(qa.verificar_sincronia([(0, 1), (0.5, 2)][::-1], 3))  # não monotônico
        self.assertTrue(qa.verificar_sincronia([(0, 5)], 3))  # fora do áudio
        self.assertTrue(qa.verificar_sincronia([(2, 1)], 3))  # fim < início

    def test_duracao(self):
        self.assertEqual(qa.checar_duracao(30), ([], []))
        self.assertEqual(qa.checar_duracao(10)[0], [])
        self.assertTrue(qa.checar_duracao(10)[1])
        self.assertTrue(qa.checar_duracao(0.5)[0])
        self.assertTrue(qa.checar_duracao(200)[0])

    def test_checar_lufs(self):
        self.assertEqual(qa.checar_lufs(-14.0), [])
        self.assertTrue(qa.checar_lufs(-20.0))
        self.assertTrue(qa.checar_lufs(float("-inf")))

    def test_parse_intervalos(self):
        log = "black_start:0 black_end:2 black_duration:2\nsilence_start: 1.0\n"
        self.assertEqual(qa.parse_intervalos(log, "black_start", "black_duration", 3), [2.0])
        self.assertEqual(qa.parse_intervalos(log, "silence_start", "silence_duration", 3), [2.0])

    def test_parse_intervalos_detalhados(self):
        log = (
            "black_start:0.000000 black_end:1.000000 black_duration:1.000000\n"
            "black_start:1.000000\n"
            "black_end:2.000000 black_duration:1.000000\n"
            "black_start:2.500000\n"
        )
        self.assertEqual(
            qa.parse_intervalos_detalhados(
                log, "black_start", "black_end", "black_duration", 3.0
            ),
            [
                {"inicio_s": 0.0, "fim_s": 1.0, "duracao_s": 1.0},
                {"inicio_s": 1.0, "fim_s": 2.0, "duracao_s": 1.0},
                {"inicio_s": 2.5, "fim_s": 3.0, "duracao_s": 0.5},
            ],
        )

    def test_detector_usa_video_reduzido_sem_audio_e_parametros_do_qa(self):
        resultado_ffmpeg = subprocess.CompletedProcess(
            args=[], returncode=0,
            stderr="black_start:1.0 black_end:2.0 black_duration:1.0",
        )
        with mock.patch.object(qa, "_rodar", return_value=resultado_ffmpeg) as rodar:
            intervalos = qa.detectar_intervalos_pretos("clip.mp4", 5.0)

        comando = rodar.call_args.args[0]
        self.assertIn("-an", comando)
        filtro = comando[comando.index("-vf") + 1]
        self.assertIn("scale=160:-2", filtro)
        self.assertIn("blackdetect=d=0.1:pix_th=0.1", filtro)
        self.assertEqual(intervalos[0]["inicio_s"], 1.0)
        self.assertEqual(intervalos[0]["fim_s"], 2.0)


class TestReal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_bom_aprovado(self):
        v = os.path.join(self.tmp.name, "bom.mp4")
        _gerar(v, volume="0.03")
        erros, _ = qa.avaliar_video(v)
        self.assertTrue(any("loudness integrada" in e for e in erros), erros)
        normalizar_loudness_arquivo(v)
        erros, avisos = qa.avaliar_video(v)
        self.assertEqual(erros, [])
        self.assertTrue(avisos)  # 3s fora do alvo 15-60
        pasta = os.path.join(self.tmp.name, "qa")
        self.assertEqual(len([f for f in os.listdir(pasta) if f.endswith(".png")]), 3)
        with open(os.path.join(pasta, "qa_report.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["erros"], [])

    def test_preto_e_silencio_reprovado(self):
        v = os.path.join(self.tmp.name, "ruim.mp4")
        _gerar(v, preto_ate=2, silencio=True)
        timeline_broll = [
            {"trecho": 1, "inicio_s": 0.0, "fim_s": 1.0, "caminho": "hook.mp4"},
            {"trecho": 2, "inicio_s": 1.0, "fim_s": 3.0, "caminho": "clip.mp4"},
        ]
        erros, _ = qa.avaliar_video(v, timeline_broll=timeline_broll)
        self.assertTrue(any("pretos" in e for e in erros), erros)
        self.assertTrue(any("silencioso" in e for e in erros), erros)
        with open(os.path.join(self.tmp.name, "qa", "qa_report.json"), encoding="utf-8") as f:
            intervalos = json.load(f)["intervalos_frames_pretos"]
        self.assertTrue(intervalos)
        self.assertAlmostEqual(intervalos[0]["inicio_s"], 0.0, delta=0.1)
        self.assertAlmostEqual(intervalos[0]["fim_s"], 2.0, delta=0.15)
        self.assertEqual(
            [trecho["caminho"] for trecho in intervalos[0]["trechos_broll"]],
            ["hook.mp4", "clip.mp4"],
        )


if __name__ == "__main__":
    unittest.main()
