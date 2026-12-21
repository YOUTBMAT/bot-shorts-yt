"""Métricas operacionais acumuladas em metricas.json a partir do run_summary."""

from datetime import datetime, timezone
import re
from urllib.parse import urlsplit
from typing import Any, Dict, List, Optional

from models.media import escrever_json_atomico, ler_json_versionado

METRICAS_PATH = "metricas.json"
METRICAS_VERSAO = 1
MAX_EXECUCOES = 200
ULTIMAS_PADRAO = 14


def url_execucao_segura(valor: object) -> Optional[str]:
    if not isinstance(valor, str) or len(valor) > 512:
        return None
    try:
        partes = urlsplit(valor)
    except ValueError:
        return None
    if (
        partes.scheme != "https"
        or not partes.hostname
        or partes.username is not None
        or partes.password is not None
        or partes.query
        or partes.fragment
    ):
        return None
    componentes = [parte for parte in partes.path.split("/") if parte]
    if (
        len(componentes) < 5
        or componentes[-3:-1] != ["actions", "runs"]
        or not re.fullmatch(r"\d+", componentes[-1])
    ):
        return None
    return valor


def registro_de_resumo(resumo: Dict[str, Any], quando: Optional[datetime] = None) -> Dict[str, Any]:
    """Converte um run_summary em um registro compacto (função pura)."""
    quando = quando or datetime.now(timezone.utc)
    etapas: List[Dict[str, Any]] = [e for e in resumo.get("etapas", []) if isinstance(e, dict)]
    falha = next((e for e in etapas if e.get("resultado") == "falha"), None)
    registro = {
        "data": quando.isoformat(timespec="seconds"),
        "resultado": resumo.get("resultado", "falha"),
        "dry_run": bool(resumo.get("dry_run", False)),
        "etapa_falha": falha.get("etapa") if falha else None,
        "categoria": falha.get("categoria") if falha else None,
        "duracao_total_s": resumo.get("duracao_total_s", 0.0),
        "duracoes_s": {e.get("etapa", "?"): e.get("duracao_s", 0.0) for e in etapas},
        "etapas_ok": [e.get("etapa", "?") for e in etapas if e.get("resultado") == "ok"],
        "fallback_midia": resumo.get("fallback_midia"),
    }
    qa = resumo.get("qa")
    if isinstance(qa, dict):
        intervalos = qa.get("intervalos_pretos")
        registro["qa"] = {
            "resultado": qa.get("resultado"),
            "erros": [str(erro)[:300] for erro in qa.get("erros", []) if isinstance(erro, str)],
            "intervalos_pretos": [
                {
                    chave: float(intervalo[chave])
                    for chave in ("inicio_s", "fim_s", "duracao_s")
                    if isinstance(intervalo, dict) and isinstance(intervalo.get(chave), (int, float))
                }
                for intervalo in intervalos
                if isinstance(intervalo, dict)
            ] if isinstance(intervalos, list) else [],
        }
    run_url = url_execucao_segura(resumo.get("gh_run_url"))
    if run_url:
        registro["gh_run_url"] = run_url
    return registro


def acumular(dados: Optional[Dict[str, Any]], registro: Dict[str, Any], maximo: int = MAX_EXECUCOES) -> Dict[str, Any]:
    """Devolve novo estado com o registro anexado, mantendo só as últimas `maximo` execuções."""
    resultado = dict(dados or {})
    execucoes = list(resultado.get("execucoes", []))
    execucoes.append(registro)
    resultado.update({"versao": METRICAS_VERSAO, "execucoes": execucoes[-maximo:]})
    return resultado


def acumular_estatisticas_youtube(
    dados: Optional[Dict[str, Any]], registros: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """Acrescenta snapshots do YouTube sem descartar outras seções de métricas."""
    resultado = dict(dados or {})
    estatisticas = resultado.get("estatisticas_youtube", [])
    if not isinstance(estatisticas, list):
        raise ValueError("A seção estatisticas_youtube de metricas.json precisa ser uma lista.")
    resultado.update({
        "versao": METRICAS_VERSAO,
        "estatisticas_youtube": [*estatisticas, *registros],
    })
    return resultado


def agregados(dados: Optional[Dict[str, Any]], ultimas: int = ULTIMAS_PADRAO) -> Dict[str, Any]:
    """Agregados das últimas `ultimas` execuções reais (dry-run não conta)."""
    todas = [r for r in (dados or {}).get("execucoes", []) if not r.get("dry_run")]
    recorte = todas[-ultimas:]
    total = len(recorte)
    sucessos = sum(1 for r in recorte if r.get("resultado") == "sucesso")
    ok_por_etapa: Dict[str, int] = {}
    falha_por_etapa: Dict[str, int] = {}
    tempos: Dict[str, List[float]] = {}
    for r in recorte:
        for etapa in r.get("etapas_ok", []):
            ok_por_etapa[etapa] = ok_por_etapa.get(etapa, 0) + 1
            tempos.setdefault(etapa, []).append(r.get("duracoes_s", {}).get(etapa, 0.0))
        if r.get("etapa_falha"):
            falha_por_etapa[r["etapa_falha"]] = falha_por_etapa.get(r["etapa_falha"], 0) + 1
    etapas = set(ok_por_etapa) | set(falha_por_etapa)
    com_fallback = [r["fallback_midia"] for r in recorte if isinstance(r.get("fallback_midia"), bool)]
    return {
        "execucoes": total,
        "taxa_sucesso": sucessos / total if total else None,
        "taxa_sucesso_por_etapa": {
            e: ok_por_etapa.get(e, 0) / (ok_por_etapa.get(e, 0) + falha_por_etapa.get(e, 0)) for e in sorted(etapas)
        },
        "tempo_medio_por_etapa_s": {e: sum(v) / len(v) for e, v in sorted(tempos.items())},
        "taxa_fallback": sum(com_fallback) / len(com_fallback) if com_fallback else None,
    }


def registrar_execucao(resumo: Dict[str, Any], caminho: str = METRICAS_PATH) -> None:
    """Lê, acumula e grava metricas.json de forma atômica. Levanta em erro de I/O ou arquivo inválido."""
    dados, _ = ler_json_versionado(caminho, "Métricas", METRICAS_VERSAO)
    escrever_json_atomico(caminho, acumular(dados, registro_de_resumo(resumo)))


def registrar_estatisticas_youtube(
    registros: List[Dict[str, Any]], caminho: str = METRICAS_PATH
) -> None:
    """Acumula snapshots públicos do YouTube em metricas.json."""
    if not registros:
        return
    dados, _ = ler_json_versionado(caminho, "Métricas", METRICAS_VERSAO)
    escrever_json_atomico(caminho, acumular_estatisticas_youtube(dados, registros))
