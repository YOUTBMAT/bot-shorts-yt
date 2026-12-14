"""QA audiovisual do vídeo final: ffprobe/ffmpeg + checagens puras.

Resultado: (erros, avisos). Erros bloqueiam o upload; avisos só vão para o log.
"""
import json
import logging
import math
import os
import re
import subprocess
from typing import Dict, List, Optional, Sequence, Tuple

from services.video.constantes import (
    AUDIO_LOUDNESS_RANGE_LU,
    AUDIO_LOUDNESS_TARGET_LUFS,
    AUDIO_LOUDNESS_TOLERANCE_LU,
    AUDIO_LOUDNESS_TRUE_PEAK_DBTP,
)

LOG = logging.getLogger(__name__)

# Padrões; os limites configuráveis são lidos do ambiente em tempo de chamada.
DURACAO_ALVO_PADRAO: Tuple[float, float] = (15.0, 60.0)  # QA_DURACAO_MIN/MAX; fora disso: aviso
DURACAO_LIMITE: Tuple[float, float] = (1.0, 180.0)  # fora disso: erro (fixo)
FPS_FAIXA_PADRAO: Tuple[float, float] = (24.0, 60.0)  # QA_FPS_MIN/MAX
PRETO_MAX_CONTINUO_PADRAO: float = 1.0  # QA_PRETO_MAX_S
PRETO_MAX_FRACAO_PADRAO: float = 0.10  # QA_PRETO_MAX_FRACAO
BLACKDETECT_D_PADRAO: float = 0.1
BLACKDETECT_PIX_TH_PADRAO: float = 0.10
SILENCIO_MAX_CONTINUO_PADRAO: float = 2.0  # QA_SILENCIO_MAX_S
CLIPPING_DB: float = -0.1
# Margens padrão (frações da tela); o video_service passa as suas.
MARGENS_PADRAO: Dict[str, float] = {"topo": 0.12, "base": 0.20, "lado": 0.08}


def _float_env(nome: str, padrao: float, maximo: Optional[float] = None) -> float:
    """Lê `nome` do ambiente agora. Vazio usa o padrão; inválido usa o padrão com aviso."""
    bruto = os.environ.get(nome, "").strip()
    if not bruto:
        return padrao
    try:
        valor = float(bruto)
    except ValueError:
        valor = math.nan
    if not math.isfinite(valor) or valor < 0 or (maximo is not None and valor > maximo):
        LOG.warning("%s=%r inválido; usando padrão %s", nome, bruto, padrao)
        return padrao
    return valor


def _faixa_env(nome_min: str, nome_max: str, padrao: Tuple[float, float]) -> Tuple[float, float]:
    minimo = _float_env(nome_min, padrao[0])
    maximo = _float_env(nome_max, padrao[1])
    if minimo > maximo:
        LOG.warning("%s > %s; usando padrão %s-%s", nome_min, nome_max, padrao[0], padrao[1])
        return padrao
    return minimo, maximo


def _rodar(cmd: List[str]) -> subprocess.CompletedProcess:
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        creationflags=flags, timeout=600,
    )


# ---------------------------------------------------------------- puras
def verificar_safe_area(
    largura: int, altura: int, x: float, y: float, w: float, h: float,
    margens: Optional[Dict[str, float]] = None,
) -> List[str]:
    """Erros se a caixa (x, y, w, h) sai da área segura de Shorts."""
    m = {**MARGENS_PADRAO, **(margens or {})}
    erros = []
    if x < largura * m["lado"] or x + w > largura * (1 - m["lado"]):
        erros.append("legenda fora da margem lateral segura")
    if y < altura * m["topo"]:
        erros.append("legenda invade a margem superior segura")
    if y + h > altura * (1 - m["base"]):
        erros.append("legenda invade a margem inferior segura")
    return erros


def verificar_sincronia(
    segmentos: Sequence[Tuple[float, float]], duracao_audio: float, tol: float = 0.25
) -> List[str]:
    """Erros se (start, end) saem do áudio, invertem ou não são monotônicos."""
    erros = []
    anterior_inicio = 0.0
    for i, (ini, fim) in enumerate(segmentos):
        if fim < ini:
            erros.append(f"segmento {i}: fim antes do início")
        if ini < anterior_inicio - 1e-6:
            erros.append(f"segmento {i}: início não monotônico")
        if ini < 0 or fim > duracao_audio + tol:
            erros.append(f"segmento {i}: fora da duração do áudio ({duracao_audio:.2f}s)")
        anterior_inicio = max(anterior_inicio, ini)
    return erros


def checar_duracao(
    duracao: float, alvo: Optional[Tuple[float, float]] = None, limite: Tuple[float, float] = DURACAO_LIMITE
) -> Tuple[List[str], List[str]]:
    alvo = alvo or _faixa_env("QA_DURACAO_MIN", "QA_DURACAO_MAX", DURACAO_ALVO_PADRAO)
    if duracao < limite[0] or duracao > limite[1]:
        return [f"duração {duracao:.1f}s fora de {limite[0]:.0f}-{limite[1]:.0f}s"], []
    if duracao < alvo[0] or duracao > alvo[1]:
        return [], [f"duração {duracao:.1f}s fora do alvo {alvo[0]:.0f}-{alvo[1]:.0f}s"]
    return [], []


def checar_lufs(integrada: float) -> List[str]:
    if not math.isfinite(integrada):
        return ["loudness integrada não pôde ser medida"]
    minimo = AUDIO_LOUDNESS_TARGET_LUFS - AUDIO_LOUDNESS_TOLERANCE_LU
    maximo = AUDIO_LOUDNESS_TARGET_LUFS + AUDIO_LOUDNESS_TOLERANCE_LU
    if not minimo <= integrada <= maximo:
        return [
            f"loudness integrada {integrada:.1f} LUFS fora do alvo "
            f"{AUDIO_LOUDNESS_TARGET_LUFS:.1f} ± {AUDIO_LOUDNESS_TOLERANCE_LU:.1f} LUFS"
        ]
    return []


def _parse_fps(texto: str) -> float:
    num, _, den = texto.partition("/")
    try:
        return float(num) / float(den or 1)
    except (ValueError, ZeroDivisionError):
        return 0.0


def parse_intervalos(stderr: str, chave_ini: str, chave_dur: str, total: float) -> List[float]:
    """Durações de intervalos (blackdetect/silencedetect). Início sem fim vai até `total`."""
    duracoes: List[float] = []
    inicio: Optional[float] = None
    for linha in stderr.splitlines():
        if re.search(rf"{chave_ini}:\s*[\d.]+", linha) and chave_dur not in linha:
            inicio = float(re.search(rf"{chave_ini}:\s*([\d.]+)", linha).group(1))
        m = re.search(rf"{chave_dur}:\s*([\d.]+)", linha)
        if m:
            duracoes.append(float(m.group(1)))
            inicio = None
    if inicio is not None:
        duracoes.append(max(total - inicio, 0.0))
    return duracoes


def parse_intervalos_detalhados(
    stderr: str, chave_ini: str, chave_fim: str, chave_dur: str, total: float
) -> List[dict]:
    """Extrai início, fim e duração de eventos ffmpeg; eventos abertos vão até `total`."""
    intervalos: List[dict] = []
    inicio: Optional[float] = None
    for linha in stderr.splitlines():
        inicio_match = re.search(rf"{re.escape(chave_ini)}:\s*([\d.]+)", linha)
        fim_match = re.search(rf"{re.escape(chave_fim)}:\s*([\d.]+)", linha)
        duracao_match = re.search(rf"{re.escape(chave_dur)}:\s*([\d.]+)", linha)
        if inicio_match:
            inicio = float(inicio_match.group(1))
        if inicio is None:
            continue
        if fim_match:
            fim = float(fim_match.group(1))
            duracao = float(duracao_match.group(1)) if duracao_match else fim - inicio
        elif duracao_match:
            duracao = float(duracao_match.group(1))
            fim = inicio + duracao
        else:
            continue
        fim = min(fim, total)
        intervalos.append({
            "inicio_s": inicio,
            "fim_s": fim,
            "duracao_s": duracao,
        })
        inicio = None

    if inicio is not None:
        fim = max(inicio, total)
        intervalos.append({
            "inicio_s": inicio,
            "fim_s": fim,
            "duracao_s": fim - inicio,
        })
    return intervalos


def _associar_trechos_broll(intervalos: List[dict], timeline_broll: Optional[Sequence[dict]]) -> List[dict]:
    if not timeline_broll:
        return intervalos

    for intervalo in intervalos:
        trechos = []
        for trecho in timeline_broll:
            try:
                inicio = float(trecho["inicio_s"])
                fim = float(trecho["fim_s"])
                caminho = str(trecho["caminho"])
            except (KeyError, TypeError, ValueError):
                continue
            sobreposicao_ini = max(intervalo["inicio_s"], inicio)
            sobreposicao_fim = min(intervalo["fim_s"], fim)
            if sobreposicao_ini < sobreposicao_fim:
                trechos.append({
                    "trecho": trecho.get("trecho"),
                    "inicio_s": inicio,
                    "fim_s": fim,
                    "caminho": caminho,
                })
        intervalo["trechos_broll"] = trechos
    return intervalos


# ---------------------------------------------------------------- ffmpeg
def _probe(caminho: str) -> dict:
    r = _rodar(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", caminho])
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "ffprobe falhou")
    return json.loads(r.stdout)


def detectar_intervalos_pretos(caminho: str, duracao: float) -> List[dict]:
    """Detecta regiões pretas no vídeo reduzido, ignorando áudio."""
    filtro = (
        f"scale=160:-2,blackdetect=d={BLACKDETECT_D_PADRAO:.1f}:"
        f"pix_th={BLACKDETECT_PIX_TH_PADRAO:.2f}"
    )
    resultado = _rodar([
        "ffmpeg", "-hide_banner", "-nostats", "-i", caminho,
        "-an", "-vf", filtro, "-f", "null", "-",
    ])
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr.strip() or "ffmpeg blackdetect falhou")
    return parse_intervalos_detalhados(
        resultado.stderr, "black_start", "black_end", "black_duration", duracao
    )


def _filtrar(caminho: str, flag: str, filtro: str) -> str:
    return _rodar(["ffmpeg", "-hide_banner", "-nostats", "-i", caminho, flag, filtro, "-f", "null", "-"]).stderr


def _medir_lufs(caminho: str) -> float:
    filtro = (
        f"loudnorm=I={AUDIO_LOUDNESS_TARGET_LUFS}:"
        f"TP={AUDIO_LOUDNESS_TRUE_PEAK_DBTP}:LRA={AUDIO_LOUDNESS_RANGE_LU}:"
        "print_format=json"
    )
    resultado = _rodar(["ffmpeg", "-hide_banner", "-nostats", "-i", caminho, "-af", filtro, "-f", "null", "-"])
    if resultado.returncode != 0:
        raise RuntimeError(resultado.stderr.strip() or "ffmpeg falhou ao medir LUFS")
    inicio = resultado.stderr.rfind("{")
    fim = resultado.stderr.find("}", inicio)
    if inicio < 0 or fim < 0:
        raise RuntimeError("ffmpeg não retornou a medição de LUFS")
    dados = json.loads(resultado.stderr[inicio:fim + 1])
    return float(dados["input_i"])


def _extrair_frames(caminho: str, duracao: float, pasta: str) -> List[str]:
    os.makedirs(pasta, exist_ok=True)
    nomes = []
    for nome, t in (("inicio", 0.0), ("meio", duracao / 2), ("fim", max(duracao - 0.1, 0.0))):
        destino = os.path.join(pasta, f"frame_{nome}.png")
        _rodar(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", caminho, "-frames:v", "1", destino])
        if os.path.isfile(destino):
            nomes.append(destino)
    return nomes


def _checar_streams(info: dict) -> Tuple[List[str], List[str], float]:
    erros: List[str] = []
    avisos: List[str] = []
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if video is None or video.get("codec_name") != "h264":
        erros.append(f"codec de vídeo {video and video.get('codec_name')} (esperado h264)")
    if audio is None or audio.get("codec_name") != "aac":
        erros.append(f"codec de áudio {audio and audio.get('codec_name')} (esperado aac)")
    if video is not None:
        fps = _parse_fps(video.get("avg_frame_rate", "0/1"))
        faixa_fps = _faixa_env("QA_FPS_MIN", "QA_FPS_MAX", FPS_FAIXA_PADRAO)
        if not faixa_fps[0] <= fps <= faixa_fps[1]:
            erros.append(f"FPS {fps:.2f} fora de {faixa_fps[0]:.0f}-{faixa_fps[1]:.0f}")
    duracao = float(info["format"].get("duration", 0) or 0)
    e, a = checar_duracao(duracao)
    return erros + e, avisos + a, duracao


def _checar_conteudo(
    caminho: str, duracao: float, timeline_broll: Optional[Sequence[dict]] = None
) -> Tuple[List[str], List[str], List[dict]]:
    erros: List[str] = []
    avisos: List[str] = []
    r = _rodar(["ffmpeg", "-v", "error", "-i", caminho, "-f", "null", "-"])
    linhas = [l for l in r.stderr.splitlines() if l.strip()]
    if r.returncode != 0 or linhas:
        erros.append(f"falha de decodificação: {' | '.join(linhas)[:200]}")
    intervalos_pretos = parse_intervalos_detalhados(
        _filtrar(
            caminho, "-vf",
            f"blackdetect=d={BLACKDETECT_D_PADRAO:.1f}:pix_th={BLACKDETECT_PIX_TH_PADRAO:.2f}",
        ),
        "black_start", "black_end", "black_duration", duracao,
    )
    intervalos_pretos = _associar_trechos_broll(intervalos_pretos, timeline_broll)
    pretos = [intervalo["duracao_s"] for intervalo in intervalos_pretos]
    limite_preto = _float_env("QA_PRETO_MAX_S", PRETO_MAX_CONTINUO_PADRAO)
    limite_fracao = _float_env("QA_PRETO_MAX_FRACAO", PRETO_MAX_FRACAO_PADRAO, maximo=1.0)
    if pretos and (max(pretos) > limite_preto or sum(pretos) > limite_fracao * duracao):
        erros.append(f"frames pretos: {sum(pretos):.1f}s (maior trecho {max(pretos):.1f}s)")
    saida_audio = _filtrar(caminho, "-af", "silencedetect=noise=-50dB:d=0.5,volumedetect")
    silencios = parse_intervalos(saida_audio, "silence_start", "silence_duration", duracao)
    limite_silencio = _float_env("QA_SILENCIO_MAX_S", SILENCIO_MAX_CONTINUO_PADRAO)
    if silencios and max(silencios) > limite_silencio:
        erros.append(f"áudio silencioso por {max(silencios):.1f}s contínuos")
    m = re.search(r"max_volume:\s*(-?[\d.]+) dB", saida_audio)
    if m and float(m.group(1)) >= CLIPPING_DB:
        avisos.append(f"possível clipping (max_volume {m.group(1)} dB)")
    try:
        erros.extend(checar_lufs(_medir_lufs(caminho)))
    except (KeyError, TypeError, ValueError, RuntimeError) as err:
        erros.append(f"falha ao medir LUFS: {err}")
    return erros, avisos, intervalos_pretos


def avaliar_video(
    caminho: str,
    pasta_qa: Optional[str] = None,
    timeline_broll: Optional[Sequence[dict]] = None,
) -> Tuple[List[str], List[str]]:
    """Roda todas as checagens; grava frames e qa_report.json em `qa/` ao lado do vídeo."""
    pasta_qa = pasta_qa or os.path.join(os.path.dirname(os.path.abspath(caminho)), "qa")
    erros: List[str] = []
    avisos: List[str] = []
    frames: List[str] = []
    intervalos_pretos: List[dict] = []
    try:
        erros, avisos, duracao = _checar_streams(_probe(caminho))
        e, a, intervalos_pretos = _checar_conteudo(caminho, duracao, timeline_broll)
        erros, avisos = erros + e, avisos + a
        frames = _extrair_frames(caminho, duracao, pasta_qa)
    except Exception as err:  # ffprobe ausente, JSON inválido, timeout...
        erros.append(f"QA não executou: {err}")
    os.makedirs(pasta_qa, exist_ok=True)
    with open(os.path.join(pasta_qa, "qa_report.json"), "w", encoding="utf-8") as f:
        json.dump({
            "video": caminho,
            "erros": erros,
            "avisos": avisos,
            "frames": frames,
            "intervalos_frames_pretos": intervalos_pretos,
        }, f, ensure_ascii=False, indent=2)
    return erros, avisos
