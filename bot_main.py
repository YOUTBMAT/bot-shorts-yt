"""Orquestração do pipeline automático de publicação de YouTube Shorts."""

import argparse
import asyncio
import hashlib
import json
import os
import re
import time
from collections import Counter
from types import ModuleType
from typing import Any, Dict, List, Optional

from services.media_service import _criar_media_manager
from services.metricas import METRICAS_PATH, registrar_execucao, url_execucao_segura
from services.editorial import registrar_historico
from services.notificacao_service import notificar_resultado
from services.preflight_service import verificar_preflight
from services.script_service import (
    HISTORICO_PATH,
    consultas_visuais_por_cena_ativas,
    gerar_roteiro_gemini,
    ultimas_cenas,
    ultimas_tentativas,
)
from services.tts_service import gerar_audio_edge_tts
from services.video_service import escolher_fundo_e_criar_video, validar_video_final
from services.youtube_statistics import ESTADO_PUBLICACAO_PATH, coletar_estatisticas_publicas
from services.youtube_service import (
    criar_plano_publicacao,
    fazer_upload_youtube,
    obter_modo_publicacao,
)

resource: Optional[ModuleType]
try:
    import resource as _resource
except ImportError:
    resource = None
else:
    resource = _resource

NARRACAO_PATH = "narracao.mp3"
LARGURA_LOG_TEMPOS = 22
RUN_SUMMARY_PATH = "run_summary.json"
MAX_MENSAGEM = 300
_TOKEN_LIKE = re.compile(r"[A-Za-z0-9_\-+=]{24,}")

# Palavras-chave por categoria, em ordem de prioridade (primeira que bater vence).
_CATEGORIAS = (
    ("credencial", ("invalid_grant", "unauthorized", "401", "credencia", "youtube_token_json", "api key",
                    "api_key", "refresh token", "token has been expired", "permission_denied", "forbidden")),
    ("quota", ("quota", "429", "rate limit", "resource_exhausted", "too many requests", "limite diário")),
    ("rede", ("timeout", "timed out", "connection", "conexão", "socket", "dns", "network", "503", "502", "504",
              "unreachable", "ssl")),
    ("render", ("ffmpeg", "moviepy", "render", "codec", "encoder")),
    ("validacao", ("não passou nos critérios", "validação", "inválido", "invalid", "vídeo vazio")),
    ("conteudo", ("roteiro", "safety", "bloquead", "blocked", "narração", "tts", "json", "conteúdo")),
)
_CAUSA_PROVAVEL = {
    "rede": "Instabilidade de rede ou serviço externo; tente novamente.",
    "quota": "Cota ou limite de requisições da API excedido.",
    "credencial": "Chave ou token inválido/expirado; veja docs/OPERACAO.md (renovação do token).",
    "render": "Falha ao montar o vídeo (FFmpeg/mídia).",
    "validacao": "O vídeo ou os dados não passaram nos critérios de qualidade.",
    "conteudo": "Roteiro ou narração inválidos ou bloqueados.",
    "desconhecido": "Causa não classificada; veja o log da execução.",
}

_diagnostico: List[Dict[str, Any]] = []


def redigir(texto: object) -> str:
    """Mascara strings longas parecidas com token/chave e limita o tamanho."""
    saida = _TOKEN_LIKE.sub("[REDIGIDO]", str(texto))
    return saida if len(saida) <= MAX_MENSAGEM else saida[:MAX_MENSAGEM] + "..."


def classificar_erro(err: BaseException, etapa: str = "") -> str:
    """Classifica pelo tipo e mensagem (inclui a causa encadeada)."""
    partes = []
    atual: Optional[BaseException] = err
    while atual is not None and len(partes) < 4:
        partes.append(f"{type(atual).__name__} {atual}")
        atual = atual.__cause__
    texto = " ".join(partes).lower()
    for categoria, palavras in _CATEGORIAS:
        if any(p in texto for p in palavras):
            return categoria
    return "render" if "render" in etapa.lower() else "desconhecido"


def _registrar_etapa(nome: str, resultado: str, duracao: float, err: Optional[BaseException] = None) -> None:
    registro: Dict[str, Any] = {"etapa": nome, "resultado": resultado, "duracao_s": round(duracao, 2)}
    if err is not None:
        registro["categoria"] = classificar_erro(err, nome)
        registro["erro"] = redigir(err)
        tentativas = getattr(err, "tentativas", None)
        if isinstance(tentativas, int):
            registro["tentativas"] = tentativas
    _diagnostico.append(registro)


def _tabela_markdown(resumo: Dict[str, Any]) -> str:
    falha = next((e for e in resumo["etapas"] if e["resultado"] == "falha"), None)
    linhas = ["## Publicação de Shorts", "", "| Resultado | Etapa que falhou | Causa provável |", "|---|---|---|"]
    etapa = falha["etapa"] if falha else "-"
    causa = _CAUSA_PROVAVEL[falha["categoria"]] if falha else "-"
    linhas.append(f"| {resumo['resultado']} | {etapa} | {causa} |")
    linhas += ["", "| Etapa | Resultado | Categoria | Tentativas | Duração (s) |", "|---|---|---|---|---|"]
    for e in resumo["etapas"]:
        linhas.append(
            f"| {e['etapa']} | {e['resultado']} | {e.get('categoria', '-')} | "
            f"{e.get('tentativas', '-')} | {e['duracao_s']} |"
        )
    linhas += [
        "",
        f"Buscas Pexels com fallback landscape: {resumo.get('pexels_fallback_landscape_buscas', 0)}",
        f"Consultas Pexels por cena: {resumo.get('pexels_scene_query_searches', 0)}",
        f"Consultas Pexels pelo dicionário fallback: "
        f"{resumo.get('pexels_dictionary_fallback_searches', 0)}",
        f"SHORTS_SCENE_QUERIES: {'on' if resumo.get('scene_queries_enabled') else 'off'}",
    ]
    contagem = Counter(t["motivo"] for t in resumo.get("tentativas_roteiro", []))
    if contagem:
        linhas += ["", "| Motivo (roteiro) | Tentativas |", "|---|---|"]
        linhas += [f"| {m} | {n} |" for m, n in sorted(contagem.items())]
    publicacao = resumo.get("publicacao")
    if isinstance(publicacao, dict):
        linhas += [
            "",
            f"Modo de publicação: {publicacao.get('modo', '-')}",
            f"Estado: {publicacao.get('status', '-')}",
        ]
        if publicacao.get("publish_at"):
            linhas.append(f"publishAt (UTC): {publicacao['publish_at']}")
        if publicacao.get("colisao_agendamento"):
            linhas.append("Agendamento existente com horário diferente; nenhum upload foi feito.")
    return "\n".join(linhas) + "\n"


def _gravar_resumo(
    resultado: str,
    dry_run: bool,
    duracao_total: float,
    fallback_midia: Optional[bool] = None,
    publicacao: Optional[Dict[str, Any]] = None,
    qa: Optional[Dict[str, Any]] = None,
    pexels_fallback_landscape_buscas: int = 0,
    pexels_scene_query_searches: int = 0,
    pexels_dictionary_fallback_searches: int = 0,
) -> Dict[str, Any]:
    """Grava run_summary.json e o GITHUB_STEP_SUMMARY; nunca derruba a execução. Devolve o resumo."""
    resumo = {
        "resultado": resultado,
        "dry_run": dry_run,
        "duracao_total_s": round(duracao_total, 2),
        "fallback_midia": fallback_midia,
        "pexels_fallback_landscape_buscas": pexels_fallback_landscape_buscas,
        "scene_queries_enabled": consultas_visuais_por_cena_ativas(),
        "pexels_scene_query_searches": pexels_scene_query_searches,
        "pexels_dictionary_fallback_searches": pexels_dictionary_fallback_searches,
        "etapas": list(_diagnostico),
        "tentativas_roteiro": ultimas_tentativas(),
    }
    if publicacao is not None:
        resumo["publicacao"] = publicacao
    if qa is not None:
        resumo["qa"] = qa
    gh_run_url = url_execucao_segura(os.environ.get("GH_RUN_URL", ""))
    if gh_run_url:
        resumo["gh_run_url"] = gh_run_url
    try:
        with open(RUN_SUMMARY_PATH, "w", encoding="utf-8") as arquivo:
            json.dump(resumo, arquivo, ensure_ascii=False, indent=2)
        caminho_step = os.environ.get("GITHUB_STEP_SUMMARY")
        if caminho_step:
            with open(caminho_step, "a", encoding="utf-8") as arquivo:
                arquivo.write(_tabela_markdown(resumo))
    except OSError as err:
        print(f"⚠️ Não foi possível gravar o resumo da execução ({redigir(err)}).")
    return resumo


def _registrar_metricas(resumo: Dict[str, Any]) -> None:
    """Acumula em metricas.json; falha aqui só avisa."""
    try:
        registrar_execucao(resumo, os.path.join(os.path.dirname(RUN_SUMMARY_PATH), METRICAS_PATH))
    except Exception as err:
        print(f"⚠️ Não foi possível gravar as métricas ({redigir(err)}).")


def _coletar_estatisticas_youtube(dry_run: bool) -> None:
    """Coleta estatísticas após execução real; falhas nunca interrompem o pipeline."""
    if dry_run:
        return
    diretorio = os.path.dirname(RUN_SUMMARY_PATH)
    try:
        coletar_estatisticas_publicas(
            os.path.join(diretorio, ESTADO_PUBLICACAO_PATH),
            os.path.join(diretorio, METRICAS_PATH),
        )
    except Exception as err:
        print(f"⚠️ Não foi possível coletar estatísticas do YouTube ({type(err).__name__}); publicação continua.")


def _resumo_qa(caminho_video: str, aprovado: bool) -> Dict[str, Any]:
    caminho_report = os.path.join(
        os.path.dirname(os.path.abspath(caminho_video)), "qa", "qa_report.json"
    )
    try:
        with open(caminho_report, encoding="utf-8") as arquivo:
            report = json.load(arquivo)
    except (OSError, ValueError) as err:
        return {
            "resultado": "aprovado" if aprovado else "reprovado",
            "erros": [f"qa_report.json indisponível: {redigir(err)}"],
            "intervalos_pretos": [],
        }
    if not isinstance(report, dict):
        return {
            "resultado": "aprovado" if aprovado else "reprovado",
            "erros": ["qa_report.json inválido"],
            "intervalos_pretos": [],
        }

    erros = report.get("erros", [])
    intervalos = report.get("intervalos_frames_pretos", [])
    return {
        "resultado": "aprovado" if aprovado else "reprovado",
        "erros": [redigir(erro) for erro in erros if isinstance(erro, str)] if isinstance(erros, list) else [],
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


def _usou_fallback_local(media_manager) -> Optional[bool]:
    """True se alguma mídia usada veio da biblioteca local/fundo.mp4; None se desconhecido."""
    if media_manager is None:
        return None
    try:
        midias = media_manager.proveniencia(media_manager.usados_nesta_execucao)
        return any(m.get("fonte") == "local" for m in midias)
    except Exception:
        return None


def _anexar_duracoes_subetapas_render(media_manager) -> None:
    duracoes = getattr(media_manager, "duracoes_render_s", None)
    if not isinstance(duracoes, dict):
        return
    etapa_render = next(
        (etapa for etapa in reversed(_diagnostico) if etapa["etapa"] == "🎬 Render"),
        None,
    )
    if etapa_render is None:
        return
    chaves = (
        "busca_selecao_pexels",
        "download_clipes",
        "transcricao_whisper",
        "composicao_encode",
    )
    etapa_render["duracoes_subetapas_s"] = {
        chave: round(float(duracoes.get(chave, 0.0)), 2) for chave in chaves
    }


def _formatar_linha_log(nome: str, status: str, duracao: float) -> str:
    pontos = max(3, LARGURA_LOG_TEMPOS - len(nome))
    return f"{nome} {'.' * pontos} {status} ({duracao:.2f}s)"


def _ram_aproximada_mb() -> float:
    if resource is None:
        return 0.0
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def _rodar_etapa(nome: str, tempos: Dict[str, float], func, *args, **kwargs):
    inicio = time.perf_counter()
    try:
        resultado = func(*args, **kwargs)
    except Exception as err:
        duracao = time.perf_counter() - inicio
        tempos[nome] = duracao
        _registrar_etapa(nome, "falha", duracao, err)
        print(_formatar_linha_log(nome, "FALHOU", duracao))
        mensagem_err = str(err)
        if mensagem_err.startswith("❌"):
            raise RuntimeError(f"❌ {nome} (via {mensagem_err[2:]})") from err
        raise RuntimeError(f"❌ {nome}: {err}") from err

    duracao = time.perf_counter() - inicio
    tempos[nome] = duracao
    _registrar_etapa(nome, "ok", duracao)
    print(_formatar_linha_log(nome, "OK", duracao))
    return resultado


def _log_tempos(tempos: Dict[str, float]) -> None:
    print("\n⏱️  Resumo de tempos:")
    for etapa, duracao in tempos.items():
        pontos = max(3, LARGURA_LOG_TEMPOS - len(etapa))
        print(f"{etapa} {'.' * pontos} {duracao:.2f}s")
    rotulo_ram = "💾 RAM aproximada (pico)"
    pontos = max(3, LARGURA_LOG_TEMPOS - len(rotulo_ram))
    print(f"{rotulo_ram} {'.' * pontos} {_ram_aproximada_mb():.0f} MB")


def _registrar_historico_roteiro(titulo: str, roteiro: str) -> None:
    """Registra o roteiro publicado; o vídeo já está no ar, então falha aqui só avisa."""
    try:
        registrar_historico(HISTORICO_PATH, titulo, roteiro)
    except Exception as err:
        print(f"⚠️ Roteiro publicado, mas o histórico não foi gravado ({redigir(err)}).")


def _dry_run_ativo(dry_run: Optional[bool]) -> bool:
    if dry_run is not None:
        return dry_run
    return os.environ.get("DRY_RUN", "").strip().lower() in ("1", "true", "yes")


def main(dry_run: Optional[bool] = None) -> None:
    """Executa em sequência roteiro, TTS, renderização e publicação.

    Em dry-run (dry_run=True ou DRY_RUN=1) para após validar o vídeo, sem upload nem estado.
    """
    dry_run = _dry_run_ativo(dry_run)
    inicio_total = time.perf_counter()
    tempos: Dict[str, float] = {}
    media_manager = None
    resultado = "falha"
    titulo: Optional[str] = None
    video_id: Optional[str] = None
    publicacao_resumo: Optional[Dict[str, Any]] = None
    qa_resumo: Optional[Dict[str, Any]] = None
    video_path: Optional[str] = None
    cenas_roteiro: List[Dict[str, Any]] = []
    _diagnostico.clear()

    try:
        modo_publicacao = obter_modo_publicacao()
        titulo, roteiro = _rodar_etapa("🧠 Gemini", tempos, gerar_roteiro_gemini)
        cenas_roteiro = (
            ultimas_cenas() if consultas_visuais_por_cena_ativas() else []
        )

        def gerar_audio():
            sucesso = asyncio.run(gerar_audio_edge_tts(roteiro, NARRACAO_PATH))
            if not sucesso:
                raise RuntimeError("❌ TTS: falha ao gerar a narração com Edge TTS.")
            return NARRACAO_PATH

        audio_path = _rodar_etapa("🎙 Narração (TTS)", tempos, gerar_audio)
        media_manager = _criar_media_manager()
        argumentos_render = {"cenas": cenas_roteiro} if cenas_roteiro else {}
        video_path = _rodar_etapa(
            "🎬 Render",
            tempos,
            escolher_fundo_e_criar_video,
            roteiro,
            audio_path,
            media_manager,
            **argumentos_render,
        )
        qa_aprovado = validar_video_final(video_path, media_manager.timeline_broll)
        qa_resumo = _resumo_qa(video_path, qa_aprovado)
        if not qa_aprovado:
            erro = ValueError("❌ CRÍTICO: o vídeo não passou nos critérios de qualidade; upload cancelado.")
            _registrar_etapa("✅ Validação", "falha", 0.0, erro)
            raise erro
        if not dry_run:
            media_manager.confirmar_usos_pendentes()
        plano_publicacao = criar_plano_publicacao(
            titulo,
            roteiro,
            media_manager.proveniencia(media_manager.usados_nesta_execucao),
            modo_publicacao,
        )
        if dry_run:
            publicacao_resumo = {
                "modo": plano_publicacao["modo"],
                "status": "DRY_RUN",
                "publish_at": plano_publicacao["publish_at"],
                "insert_body": plano_publicacao["body"],
            }
            print(
                "🧪 Plano de videos.insert (nenhuma chamada será feita):\n"
                + json.dumps(plano_publicacao["body"], ensure_ascii=False, indent=2)
            )
            roteiro_hash = hashlib.sha256(roteiro.encode("utf-8")).hexdigest()
            print(
                f"🧪 DRY-RUN: upload ignorado.\n  vídeo: {os.path.abspath(video_path)}\n"
                f"  título: {titulo}\n  hash do roteiro: {roteiro_hash}\n  caracteres do roteiro: {len(roteiro)}"
            )
        else:
            resultado_publicacao = _rodar_etapa(
                "🚀 Upload", tempos, fazer_upload_youtube, video_path, titulo, roteiro,
                midias=media_manager.proveniencia(media_manager.usados_nesta_execucao),
                modo=plano_publicacao["modo"],
                publish_at=plano_publicacao["publish_at"],
            )
            video_id = resultado_publicacao.video_id
            publicacao_resumo = {
                "modo": plano_publicacao["modo"],
                "status": resultado_publicacao.status,
                "publish_at": resultado_publicacao.publish_at,
                "video_id": video_id,
                "reutilizada": resultado_publicacao.reutilizada,
                "colisao_agendamento": resultado_publicacao.colisao_agendamento,
                "publish_at_solicitado": plano_publicacao["publish_at"],
            }
            if not resultado_publicacao.reutilizada:
                _registrar_historico_roteiro(titulo, roteiro)
    except Exception as err:
        print(f"\n{err}")
        tempos["🏁 Total (com erro)"] = time.perf_counter() - inicio_total
        _log_tempos(tempos)
        raise SystemExit(1)
    else:
        tempos["🏁 Total"] = time.perf_counter() - inicio_total
        _log_tempos(tempos)
        resultado = "dry-run" if dry_run else "sucesso"
    finally:
        pexels_provider = getattr(media_manager, "provider", None)
        pexels_fallback_landscape_buscas = getattr(
            pexels_provider, "fallback_landscape_searches", 0
        )
        if not isinstance(pexels_fallback_landscape_buscas, int):
            pexels_fallback_landscape_buscas = 0
        pexels_scene_query_searches = getattr(pexels_provider, "scene_query_searches", 0)
        pexels_dictionary_fallback_searches = getattr(
            pexels_provider, "dictionary_fallback_searches", 0
        )
        if not isinstance(pexels_scene_query_searches, int):
            pexels_scene_query_searches = 0
        if not isinstance(pexels_dictionary_fallback_searches, int):
            pexels_dictionary_fallback_searches = 0
        _anexar_duracoes_subetapas_render(media_manager)
        print(
            f"🔎 Pexels fallback landscape: {pexels_fallback_landscape_buscas} "
            "busca(s) nesta execução."
        )
        print(
            f"🔎 Pexels scene query/dictionary fallback: "
            f"{pexels_scene_query_searches}/{pexels_dictionary_fallback_searches} busca(s)."
        )
        resumo = _gravar_resumo(
            resultado, dry_run, time.perf_counter() - inicio_total,
            _usou_fallback_local(media_manager), publicacao_resumo, qa_resumo,
            pexels_fallback_landscape_buscas=pexels_fallback_landscape_buscas,
            pexels_scene_query_searches=pexels_scene_query_searches,
            pexels_dictionary_fallback_searches=pexels_dictionary_fallback_searches,
        )
        _registrar_metricas(resumo)
        _coletar_estatisticas_youtube(dry_run)
        if not dry_run:
            notificar_resultado(resumo, titulo, video_id)
        if os.path.exists(NARRACAO_PATH):
            os.remove(NARRACAO_PATH)
        if media_manager is not None:
            media_manager.limpar_cache_temporario()


if __name__ == "__main__":
    _parser = argparse.ArgumentParser(description=__doc__)
    _modo = _parser.add_mutually_exclusive_group()
    _modo.add_argument("--dry-run", action="store_true", help="roda até validar o vídeo, sem upload")
    _modo.add_argument("--check", action="store_true", help="valida pré-requisitos sem gerar nem publicar")
    _args = _parser.parse_args()
    if _args.check:
        raise SystemExit(0 if verificar_preflight() else 1)
    main(dry_run=True if _args.dry_run else None)
