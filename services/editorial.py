"""Checagens editoriais puras (sem rede) para roteiros de Shorts.

Limiares (ajustáveis nas constantes abaixo):
- SIMILARIDADE_MAX = 0.6: Jaccard de palavras normalizadas (minúsculas, sem
  acento/pontuação) contra os últimos HISTORICO_JANELA roteiros; >= limiar rejeita.
- Fala pt-BR ~ CARACTERES_POR_SEGUNDO = 15 (faixa 14-16). Duração estimada
  = caracteres / 15, aceita entre DURACAO_MIN_S e DURACAO_MAX_S (Short <= 60s).
- Ritmo: nenhuma frase com mais de FRASE_MAX_PALAVRAS palavras.
- Título x conteúdo: ao menos 1 palavra-chave do título (>= 4 letras, fora
  stopwords) aparece no roteiro, comparando pelos 5 primeiros caracteres
  (tolera flexão: descobriu/descobriram).
"""
import hashlib
import re
import unicodedata
from datetime import datetime, timezone
from typing import List, Optional

from models.media import ArquivoEstadoInvalidoError, escrever_json_atomico, ler_json_versionado

VERSAO_HISTORICO = 1

SIMILARIDADE_MAX = 0.6
HISTORICO_JANELA = 30
HISTORICO_MAX_ENTRADAS = 200
CARACTERES_POR_SEGUNDO = 15.0
DURACAO_MIN_S = 20.0
DURACAO_MAX_S = 58.0
FRASE_MAX_PALAVRAS = 25
PREFIXO_TITULO = 5

STOPWORDS = {
    "isso", "esse", "essa", "esses", "essas", "este", "esta", "isto", "para",
    "pois", "como", "mais", "muito", "sobre", "qual", "quem", "onde", "tudo",
    "nada", "ninguem", "alguem", "porque", "quando", "ainda", "mesmo", "pela",
    "pelo", "pelas", "pelos", "uma", "umas", "uns", "dos", "das", "nos", "nas",
    "com", "sem", "que", "por", "realmente", "consegue", "podem", "pode",
}

VEREDITO_OK = "suportada"


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in decomposto if unicodedata.category(c) != "Mn")


def palavras(texto: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", _sem_acento(texto))


def similaridade(a: str, b: str) -> float:
    """Jaccard entre os conjuntos de palavras (0.0 a 1.0)."""
    sa, sb = set(palavras(a)), set(palavras(b))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def hash_roteiro(roteiro: str) -> str:
    return hashlib.sha256(" ".join(palavras(roteiro)).encode("utf-8")).hexdigest()


def duracao_estimada(roteiro: str) -> float:
    return len(roteiro.strip()) / CARACTERES_POR_SEGUNDO


def frases(roteiro: str) -> List[str]:
    return [f.strip() for f in re.split(r"[.!?…]+", roteiro) if f.strip()]


def titulo_coerente(titulo: str, roteiro: str) -> bool:
    chaves = {p[:PREFIXO_TITULO] for p in palavras(titulo) if len(p) >= 4 and p not in STOPWORDS}
    if not chaves:
        return True
    corpo = {p[:PREFIXO_TITULO] for p in palavras(roteiro)}
    return bool(chaves & corpo)


def problemas_qualidade(titulo: str, roteiro: str) -> List[str]:
    """Lista de motivos de rejeição por qualidade (vazia = ok)."""
    motivos = []
    dur = duracao_estimada(roteiro)
    if not DURACAO_MIN_S <= dur <= DURACAO_MAX_S:
        motivos.append(f"duração estimada {dur:.0f}s fora de {DURACAO_MIN_S:.0f}-{DURACAO_MAX_S:.0f}s")
    longas = [f for f in frases(roteiro) if len(f.split()) > FRASE_MAX_PALAVRAS]
    if longas:
        motivos.append(f"{len(longas)} frase(s) com mais de {FRASE_MAX_PALAVRAS} palavras")
    if not titulo_coerente(titulo, roteiro):
        motivos.append("título sem nenhuma palavra-chave presente no roteiro")
    return motivos


def problemas_novidade(roteiro: str, historico: List[dict]) -> List[str]:
    """Rejeita roteiro parecido (>= SIMILARIDADE_MAX) com os últimos N do histórico."""
    h = hash_roteiro(roteiro)
    for item in historico[-HISTORICO_JANELA:]:
        if item.get("hash") == h:
            return ["roteiro idêntico a um já publicado"]
        sim = similaridade(roteiro, item.get("roteiro", ""))
        if sim >= SIMILARIDADE_MAX:
            return [f"similaridade {sim:.2f} >= {SIMILARIDADE_MAX} com '{item.get('titulo', '?')}'"]
    return []


def normalizar_alegacoes(bruto: object) -> List[dict]:
    """Converte a lista do modelo em [{texto, fonte_nome, fonte_url}]; ValueError se malformada.

    Lista vazia é aceita (roteiro sem fatos a verificar)."""
    if not isinstance(bruto, list):
        raise ValueError("Lista de alegações ausente ou malformada.")
    saida = []
    for i, item in enumerate(bruto):
        if not isinstance(item, dict):
            raise ValueError(f"Alegação {i} malformada.")
        fonte = item.get("fonte") if isinstance(item.get("fonte"), dict) else {}
        texto = str(item.get("texto", "")).strip()
        nome = str(fonte.get("nome", "")).strip()
        url = str(fonte.get("url", "")).strip()
        if not texto:
            raise ValueError(f"Alegação {i} sem texto.")
        if not nome or not re.match(r"https?://\S+\.\S+", url):
            raise ValueError(f"Alegação {i} sem fonte (nome + URL http/https): {texto[:60]}")
        saida.append({"texto": texto, "fonte_nome": nome, "fonte_url": url})
    return saida


def alegacoes_reprovadas(alegacoes: List[dict], revisao: object) -> List[str]:
    """Motivos de rejeição a partir da revisão {"avaliacoes":[{"indice":n,"veredito":...}]}.

    Alegação sem veredito explícito 'suportada' conta como duvidosa.
    """
    itens = revisao.get("avaliacoes") if isinstance(revisao, dict) else None
    vereditos = {}
    for it in itens if isinstance(itens, list) else []:
        if isinstance(it, dict) and isinstance(it.get("indice"), int):
            vereditos[it["indice"]] = str(it.get("veredito", "")).strip().lower()
    return [
        f"alegação duvidosa: {a['texto'][:60]}"
        for i, a in enumerate(alegacoes)
        if vereditos.get(i) != VEREDITO_OK
    ]


def carregar_historico(caminho: str) -> List[dict]:
    """Lê o histórico. Inexistente = vazio; corrompido/versão futura = ArquivoEstadoInvalidoError.

    Aceita o formato antigo (lista pura, versão 0) e o atual {"versao": 1, "itens": [...]}.
    """
    dados, _ = ler_json_versionado(caminho, "Histórico de roteiros", VERSAO_HISTORICO)
    if dados is None:
        return []
    itens = dados.get("itens") if isinstance(dados, dict) else dados
    if not isinstance(itens, list):
        raise ArquivoEstadoInvalidoError(f"Histórico de roteiros: formato inválido em '{caminho}'.")
    return itens


def registrar_historico(caminho: str, titulo: str, roteiro: str, agora: Optional[datetime] = None) -> None:
    historico = carregar_historico(caminho)
    historico.append({
        "titulo": titulo,
        "roteiro": roteiro,
        "data": (agora or datetime.now(timezone.utc)).isoformat(),
        "hash": hash_roteiro(roteiro),
    })
    escrever_json_atomico(
        caminho, {"versao": VERSAO_HISTORICO, "itens": historico[-HISTORICO_MAX_ENTRADAS:]}
    )
