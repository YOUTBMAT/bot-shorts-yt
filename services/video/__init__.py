"""Pacote de vídeo: transcrição, legendas, efeitos, áudio, composição e validação."""

from PIL import Image

if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.Resampling.LANCZOS
