"""Verificações locais para detectar problemas antes de gerar um vídeo."""

import json
import os
import shutil
from typing import Tuple

import requests
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

from services.media.constantes import VIDEO_FUNDO_PATH
from services.video.constantes import MUSICA_PATH

YOUTUBE_UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
DISCO_LIVRE_MINIMO_BYTES = 1024**3
_CAMINHOS_FONTE = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "DejaVuSans-Bold.ttf",
)


def _verificar_token_youtube() -> Tuple[bool, str]:
    token_json = os.environ.get("YOUTUBE_TOKEN_JSON", "")
    if not token_json:
        return False, "YOUTUBE_TOKEN_JSON ausente."
    try:
        info = json.loads(token_json)
    except ValueError:
        return False, "YOUTUBE_TOKEN_JSON nao contem JSON valido."
    if not isinstance(info, dict):
        return False, "YOUTUBE_TOKEN_JSON deve conter um objeto JSON."

    try:
        credenciais = Credentials.from_authorized_user_info(info)
    except (TypeError, ValueError):
        return False, "YOUTUBE_TOKEN_JSON nao contem credenciais OAuth reconhecidas."

    escopos = set(credenciais.scopes or [])
    if escopos != {YOUTUBE_UPLOAD_SCOPE}:
        return False, "O token deve conter somente o escopo youtube.upload."

    try:
        credenciais.refresh(Request())
    except GoogleAuthError as err:
        if "invalid_grant" in str(err).lower():
            return False, "Refresh OAuth rejeitado (invalid_grant); renove YOUTUBE_TOKEN_JSON."
        return False, "Nao foi possivel renovar o token OAuth; verifique rede e credenciais."
    except (requests.RequestException, OSError):
        return False, "Nao foi possivel conectar para renovar o token OAuth."
    return True, "token OAuth renovado; escopo minimo youtube.upload confirmado."


def _resultado(nome: str, ok: bool, detalhe: str, obrigatorio: bool = True) -> bool:
    if ok:
        print(f"[OK] {nome}: {detalhe}")
        return True
    marcador = "[ERRO]" if obrigatorio else "[AVISO]"
    print(f"{marcador} {nome}: {detalhe}")
    return not obrigatorio


def verificar_preflight() -> bool:
    """Valida ferramentas, configuração e espaço sem gerar mídia nem publicar."""
    falhas = 0

    for ferramenta in ("ffmpeg", "ffprobe"):
        encontrado = shutil.which(ferramenta)
        if not _resultado(ferramenta, bool(encontrado), "encontrado" if encontrado else "nao encontrado"):
            falhas += 1

    chave_gemini = bool(os.environ.get("GEMINI_API_KEY", "").strip())
    if not _resultado(
        "GEMINI_API_KEY", chave_gemini, "configurada" if chave_gemini else "ausente"
    ):
        falhas += 1
    chave_pexels = bool(os.environ.get("PEXELS_API_KEY", "").strip())
    _resultado(
        "PEXELS_API_KEY", chave_pexels,
        "configurada; midia remota disponivel" if chave_pexels else "ausente; sera usada midia local",
        obrigatorio=False,
    )

    token_ok, token_detalhe = _verificar_token_youtube()
    if not _resultado("YouTube OAuth", token_ok, token_detalhe):
        falhas += 1

    try:
        with open(VIDEO_FUNDO_PATH, "rb") as arquivo:
            cabecalho = arquivo.read(64)
        fundo_ok = not cabecalho.startswith(b"version https://git-lfs.github.com/spec/v1")
        fundo_detalhe = "arquivo disponivel" if fundo_ok else "ponteiro Git LFS; execute git lfs pull"
    except OSError:
        fundo_ok = False
        fundo_detalhe = f"arquivo ausente ou ilegivel ({VIDEO_FUNDO_PATH})"
    if not _resultado("Video de fallback", fundo_ok, fundo_detalhe):
        falhas += 1

    musica_ok = os.path.isfile(MUSICA_PATH)
    _resultado(
        "Musica de fundo", musica_ok,
        "arquivo disponivel" if musica_ok else "ausente; o video sera gerado sem musica",
        obrigatorio=False,
    )

    fonte = next((caminho for caminho in _CAMINHOS_FONTE if os.path.isfile(caminho)), None)
    _resultado(
        "Fonte de legenda", fonte is not None,
        fonte or "fontes DejaVu/Arial nao encontradas; Pillow usara a fonte padrao",
        obrigatorio=False,
    )

    try:
        livre = shutil.disk_usage(os.getcwd()).free
        espaco_ok = livre >= DISCO_LIVRE_MINIMO_BYTES
        espaco_detalhe = f"{livre / (1024**3):.1f} GiB livres"
    except OSError:
        espaco_ok = False
        espaco_detalhe = "nao foi possivel verificar o espaco livre"
    if not _resultado("Espaco em disco", espaco_ok, espaco_detalhe):
        falhas += 1

    print("INFO Cota YouTube: consulte o Google Cloud Console; a API nao expoe saldo diario com o escopo minimo.")
    if falhas:
        print(f"[ERRO] Preflight reprovado: {falhas} verificacao(oes) obrigatoria(s) falharam.")
        return False
    print("[OK] Preflight concluido.")
    return True
