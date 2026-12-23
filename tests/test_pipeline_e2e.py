"""Pipeline ponta a ponta em dry-run, offline: só Gemini, edge-tts, Whisper e Pexels são fakes.

Render, legendas, validação e QA audiovisual rodam de verdade (lento: ~1-2 min).
Todo estado/saída relativo ao cwd vai para um tempdir (o teste faz chdir nele).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _helpers  # noqa: E402,F401  (stubs de dependências pesadas + sys.path)

import bot_main  # noqa: E402
from services import script_service, tts_service  # noqa: E402
from services.video import transcricao  # noqa: E402

DURACAO_AUDIO = 25
ROTEIRO = (
    "A NASA descobriu algo estranho no oceano de Europa. "
    "Debaixo de uma casca de gelo gigante existe água líquida. "
    "Os cientistas acreditam que ela guarda mais água que todos os oceanos da Terra. "
    "Ninguém sabe se existe vida lá embaixo. "
    "Mas a missão Europa Clipper vai tentar descobrir isso. "
    "Ela estuda o oceano escondido usando radar e instrumentos sensíveis. "
    "Talvez a resposta mude para sempre a nossa visão do universo."
)
TITULO = "A NASA descobriu um oceano escondido"
RESPOSTA_ROTEIRO = {
    "titulo": TITULO,
    "roteiro": ROTEIRO,
    "alegacoes": [{"texto": "Europa tem um oceano sob o gelo",
                   "fonte": {"nome": "NASA", "url": "https://science.nasa.gov/jupiter-moons/europa/"}}],
}


def _ffmpeg(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *args], check=True)


class _FakeGeminiClient:
    def __init__(self, *a, **k):
        self.models = self

    def generate_content(self, model, contents, config=None):
        if "verificador de fatos" in contents:
            dados = {"avaliacoes": [{"indice": 0, "veredito": "suportada"}]}
        else:
            dados = RESPOSTA_ROTEIRO
        return types.SimpleNamespace(text=json.dumps(dados))


class _FakeCommunicate:
    def __init__(self, texto, voz):
        pass

    async def save(self, caminho):
        _ffmpeg("-f", "lavfi", "-i", f"sine=frequency=220:duration={DURACAO_AUDIO}",
                "-filter:a", "volume=0.5", caminho)


class _FakeWhisper:
    def __init__(self, *a, **k):
        pass

    def transcribe(self, audio, **kw):
        palavras = ROTEIRO.split()
        passo = (DURACAO_AUDIO - 1.0) / len(palavras)
        words = [types.SimpleNamespace(word=f" {p}", start=0.2 + i * passo, end=0.2 + (i + 1) * passo - 0.02)
                 for i, p in enumerate(palavras)]
        return [types.SimpleNamespace(words=words)], None


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg indisponível")
class PipelineE2ETest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cwd = os.getcwd()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.addCleanup(os.chdir, self.cwd)
        os.chdir(self.tmp)  # arquivos relativos (vídeo, resumo, metricas, media_history, cache) ficam aqui

        pasta = os.path.join(self.tmp, "assets", "videos")
        os.makedirs(pasta)
        for nome, rate in (("a.mp4", 24), ("b.mp4", 25)):
            _ffmpeg("-f", "lavfi", "-i", f"testsrc2=size=1080x1920:rate={rate}:duration=30",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", os.path.join(pasta, nome))

        self.historico = os.path.join(self.tmp, "historico_roteiros.json")
        patches = [
            mock.patch.dict(os.environ, {"GEMINI_API_KEY": "fake", "DRY_RUN": ""}),
            mock.patch.object(script_service, "HISTORICO_PATH", self.historico),
            mock.patch.object(bot_main, "HISTORICO_PATH", self.historico),
            mock.patch.object(script_service, "META_PATH", os.path.join(self.tmp, "roteiro_meta.json")),
            mock.patch.object(script_service.genai, "Client", _FakeGeminiClient),
            mock.patch.object(tts_service.edge_tts, "Communicate", _FakeCommunicate),
            mock.patch.object(transcricao, "WhisperModel", _FakeWhisper),
        ]
        self.upload = mock.Mock()
        patches.append(mock.patch.object(bot_main, "fazer_upload_youtube", self.upload))
        os.environ.pop("PEXELS_API_KEY", None)
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_dry_run_completo(self):
        bot_main.main(dry_run=True)

        from services.video_service import validar_video_final
        video = os.path.join(self.tmp, "video_final.mp4")
        self.assertTrue(os.path.isfile(video))
        self.assertTrue(validar_video_final(video))

        with open(os.path.join(self.tmp, "run_summary.json"), encoding="utf-8") as f:
            resumo = json.load(f)
        self.assertEqual(resumo.get("resultado"), "dry-run")
        self.assertTrue(resumo.get("dry_run"))
        etapa_render = next(e for e in resumo["etapas"] if e["etapa"] == "🎬 Render")
        duracoes = etapa_render["duracoes_subetapas_s"]
        self.assertEqual(set(duracoes), {
            "busca_selecao_pexels",
            "download_clipes",
            "transcricao_whisper",
            "composicao_encode",
        })
        self.assertTrue(all(isinstance(valor, (int, float)) and valor >= 0 for valor in duracoes.values()))

        self.upload.assert_not_called()
        self.assertFalse(os.path.exists(self.historico))


if __name__ == "__main__":
    unittest.main()
