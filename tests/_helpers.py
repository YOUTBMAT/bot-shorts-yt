"""Helpers e fakes compartilhados pelos testes de Pexels/B-roll/video."""

import os
import sys
import types

# O codigo imprime emojis; em Windows o stdout cp1252 levantaria UnicodeEncodeError.
for _fluxo in (sys.stdout, sys.stderr):
    if hasattr(_fluxo, "reconfigure"):
        _fluxo.reconfigure(errors="replace")


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)


def _stub_module(name: str, **attrs) -> types.ModuleType:
    modulo = types.ModuleType(name)
    for chave, valor in attrs.items():
        setattr(modulo, chave, valor)
    sys.modules[name] = modulo
    return modulo


def _instalar_stubs_de_dependencias_pesadas() -> None:
    """Registra stubs para dependências pesadas que não estejam instaladas."""

    class _Generico:
        def __init__(self, *args, **kwargs):
            pass

    if "moviepy.editor" not in sys.modules:
        try:
            import moviepy.editor  # noqa: F401
        except ImportError:
            moviepy_editor = _stub_module(
                "moviepy.editor",
                VideoFileClip=_Generico,
                AudioFileClip=_Generico,
                CompositeAudioClip=_Generico,
                VideoClip=_Generico,
                TextClip=_Generico,
                CompositeVideoClip=_Generico,
                concatenate_videoclips=lambda clips, **kw: _Generico(),
            )
            _stub_module("moviepy", editor=moviepy_editor)
            _stub_module("moviepy.audio")
            _stub_module("moviepy.audio.fx")
            _stub_module(
                "moviepy.audio.fx.all",
                audio_fadein=lambda clip, *a, **k: clip,
                audio_fadeout=lambda clip, *a, **k: clip,
            )

    try:
        import google  # noqa: F401
    except ImportError:
        _stub_module("google")

    if "google.genai" not in sys.modules:
        try:
            import google.genai  # noqa: F401
        except ImportError:
            _stub_module("google.genai", Client=_Generico)
            _stub_module("google.genai.types", GenerateContentConfig=_Generico)

    if "google.api_core.client_options" not in sys.modules:
        try:
            import google.api_core.client_options  # noqa: F401
        except ImportError:
            _stub_module("google.api_core")
            _stub_module("google.api_core.client_options", ClientOptions=_Generico)

    if "google.cloud.texttospeech" not in sys.modules:
        try:
            import google.cloud.texttospeech  # noqa: F401
        except ImportError:
            _stub_module("google.cloud")
            _stub_module(
                "google.cloud.texttospeech",
                TextToSpeechClient=_Generico,
                SynthesisInput=_Generico,
                VoiceSelectionParams=_Generico,
                AudioConfig=_Generico,
                AudioEncoding=types.SimpleNamespace(MP3=1),
            )

    if "google.oauth2.credentials" not in sys.modules:
        try:
            import google.oauth2.credentials  # noqa: F401
        except ImportError:
            _stub_module("google.oauth2")
            _stub_module("google.oauth2.credentials", Credentials=_Generico)

    if "elevenlabs.client" not in sys.modules:
        try:
            import elevenlabs.client  # noqa: F401
        except ImportError:
            _stub_module("elevenlabs")
            _stub_module("elevenlabs.client", ElevenLabs=_Generico)

    if "openai" not in sys.modules:
        try:
            import openai  # noqa: F401
        except ImportError:
            _stub_module("openai", OpenAI=_Generico)

    if "faster_whisper" not in sys.modules:
        try:
            import faster_whisper  # noqa: F401
        except ImportError:
            _stub_module("faster_whisper", WhisperModel=_Generico)

    if "googleapiclient.discovery" not in sys.modules:
        try:
            import googleapiclient.discovery  # noqa: F401
        except ImportError:
            _stub_module("googleapiclient")
            _stub_module("googleapiclient.discovery", build=lambda *a, **k: None)
            _stub_module("googleapiclient.http", MediaFileUpload=_Generico)


_instalar_stubs_de_dependencias_pesadas()
from models.media import FundoInvalidoError, MediaItem  # noqa: E402
from services import media_service, video_service  # noqa: E402


# ===========================================================================
# Dublês de teste (fakes) usados em vários casos abaixo
# ===========================================================================
class FakeMediaProvider(media_service.MediaProvider):
    """MediaProvider totalmente controlável para testes: devolve exatamente
    os `MediaItem`s configurados, valida conforme uma lista/branco de
    aprovação, e registra descartes para inspeção."""

    def __init__(self, itens=None, validos=None, falha_listar: Exception = None):
        self.itens = itens or []
        self.validos = validos if validos is not None else {item.caminho for item in self.itens}
        self.falha_listar = falha_listar
        self.descartados = []

    def listar_videos(self, contexto=None):
        if self.falha_listar:
            raise self.falha_listar
        return list(self.itens)

    def validar_video(self, item):
        return item.caminho in self.validos

    def descartar(self, item):
        self.descartados.append(item)


def _media_item(caminho: str) -> MediaItem:
    return MediaItem(caminho=caminho, categoria="teste", tipo="video")


class FakeClip:
    """Substituto controlável de VideoFileClip/VideoClip para os testes de
    `_preparar_clip_de_fundo` / `_validar_arquivo_video` — evita precisar
    de um arquivo .mp4 de verdade e de ffmpeg no ambiente de teste."""

    def __init__(self, duration=10.0, size=(1920, 1080)):
        self.duration = duration
        self.size = size
        self.closed = False
        self.subclip_chamado_com = None

    def get_frame(self, t):
        import numpy as np

        return np.zeros((self.size[1], self.size[0], 3), dtype="uint8")

    def subclip(self, inicio, fim):
        self.subclip_chamado_com = (inicio, fim)
        clone = FakeClip(duration=fim - inicio, size=self.size)
        return clone

    def close(self):
        self.closed = True


def _palavra(texto: str, start: float, end: float, index: int) -> "services.video_service.PalavraLegenda":
    return video_service.PalavraLegenda(palavra=texto, start=start, end=end, duration=end - start, index=index)
