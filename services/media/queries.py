"""Geração de queries visuais de busca a partir do texto do roteiro."""

import re
from typing import Dict, List

from services.media.constantes import MAX_PALAVRAS_CHAVE_PESQUISA, PEXELS_MIN_PALAVRA_LEN, PEXELS_PALAVRAS_ABSTRATAS, STOPWORDS_PESQUISA, _normalizar_termo_visual
from services.media.vocabulario import CONCEITOS_CONTEXTUAIS_PT_EN, PEXELS_QUERIES_FALLBACK_GENERICAS, TERMOS_VISUAIS_PT_EN


def _formas_base(palavra: str) -> List[str]:
    """Candidatas de singular/masculino/stem leve de uma palavra já
    normalizada (sem acento): a própria palavra primeiro, depois
    -oes/-aes/-ais/-eis/-ns, -es, -s e feminino -a -> -o."""
    formas = [palavra]
    regras = (("oes", "ao"), ("aes", "ao"), ("ais", "al"), ("eis", "el"), ("ns", "m"), ("es", ""), ("s", ""))
    for sufixo, troca in regras:
        if palavra.endswith(sufixo) and len(palavra) > len(sufixo) + 2:
            formas.append(palavra[: -len(sufixo)] + troca)
    for forma in list(formas):
        if forma.endswith("a") and len(forma) > 3:
            formas.append(forma[:-1] + "o")
    return formas


def _chave_no_vocabulario(palavra: str, vocabulario: Dict[str, List[str]]) -> str:
    """Primeira forma de `palavra` presente em `vocabulario` ('' se nenhuma)."""
    return next((f for f in _formas_base(palavra) if f in vocabulario), "")


class PexelsQueriesMixin:
    """Geração determinística de queries por dicionário."""

    # --- queries visuais (Fase 2, refinado na Fase 2.1) --------------------
    def _gerar_queries_visuais(self, texto: str, contexto: str = "") -> List[str]:
        """Gera até `MAX_PALAVRAS_CHAVE_PESQUISA` queries de busca VISUAIS,
        SEMÂNTICAS e compostas a partir de `texto` (o roteiro inteiro, na
        chamada de `listar_videos()`, ou o texto de UM trecho, na chamada
        de `listar_videos_contextual()` — funciona igual para os dois).

        Fase 2.1 (auditoria de qualidade das queries): a versão anterior
        caía, na ausência de uma entidade conhecida, para as próprias
        palavras em português que sobrassem dos filtros — o que produzia
        queries inúteis para trechos sem substantivo concreto reconhecido
        (ex.: "estamos", "falando", "corpo", "morte" viravam queries
        literais, e o Pexels não achava nada). Esta versão nunca mais
        expõe uma palavra solta em português como query: passa a usar
        DUAS camadas de dicionário — a antiga (`TERMOS_VISUAIS_PT_EN`,
        entidades nomeadas: "cachalote", "saturno"...) e uma nova
        (`CONCEITOS_CONTEXTUAIS_PT_EN`, palavras-gatilho de CONTEXTO —
        substantivo genérico, qualificador ou ação — que já bastam para um
        conceito visual mesmo sem entidade nomeada por perto: "criatura",
        "profundezas", "nadando", "perigoso"...). Se nada do texto bater em
        nenhum dos dois, cai para um pequeno conjunto de queries genéricas
        JÁ COMPOSTAS em inglês (`PEXELS_QUERIES_FALLBACK_GENERICAS`) — nunca
        mais para uma palavra crua.

        Heurística determinística por dicionário (sem IA/embeddings/NLP
        pesado, de propósito — ver item 18 da Fase 2.1): olha o TEXTO
        INTEIRO do trecho (não só as primeiras palavras), então um conceito
        que só aparece no meio ou no fim ("...que navega pelas
        profundezas") ainda é encontrado.

        Prioridade (mais específico primeiro, cascata preservada): 1)
        entidades nomeadas; 2) conceitos/contexto; 3) fallback genérico —
        só quando as duas primeiras camadas não renderam NADA. Diferença
        importante em relação à versão anterior: se as camadas 1+2 juntas
        renderem menos que `MAX_PALAVRAS_CHAVE_PESQUISA` queries, a função
        devolve só o que encontrou (queries melhores, não mais queries —
        ver item 10 da Fase 2.1), em vez de completar o restante com
        palavras soltas de qualidade duvidosa.

        `contexto` (opcional): roteiro inteiro, usado só quando `texto` não
        rende nenhuma query específica.
        """
        queries = self._queries_do_texto(texto)
        # Trecho sozinho sem nada reconhecível: tenta as palavras-chave mais
        # frequentes do roteiro inteiro antes de cair no genérico.
        if not queries and contexto:
            queries = self._queries_do_texto(contexto)

        # 3ª camada — nada no texto bateu em nenhum dos dois dicionários:
        # fallback genérico já composto em inglês, nunca uma palavra crua.
        if not queries:
            queries = list(PEXELS_QUERIES_FALLBACK_GENERICAS)[:MAX_PALAVRAS_CHAVE_PESQUISA]
            print(f"   [FALLBACK GENERICO] nenhuma query especifica; usando {queries}")

        return queries

    def _queries_do_texto(self, texto: str) -> List[str]:
        """1ª camada (entidades) + 2ª camada (conceitos) para um texto; []
        se nada bater. Palavras são normalizadas (acento, plural, feminino)."""
        contagem: Dict[str, int] = {}
        for palavra in re.findall(r"[A-Za-zÀ-ÿ]+", texto):
            normalizada = _normalizar_termo_visual(palavra)
            if normalizada in STOPWORDS_PESQUISA or normalizada in PEXELS_PALAVRAS_ABSTRATAS:
                continue
            entidade = _chave_no_vocabulario(normalizada, TERMOS_VISUAIS_PT_EN)
            conceito = _chave_no_vocabulario(normalizada, CONCEITOS_CONTEXTUAIS_PT_EN)
            # Palavras curtas só valem se forem termos do vocabulário (lua, sol, dna).
            if len(normalizada) < PEXELS_MIN_PALAVRA_LEN and not (entidade or conceito):
                continue
            contagem[normalizada] = contagem.get(normalizada, 0) + 1

        # Frequência desc; sorted é estável, então empate = 1ª aparição.
        palavras_por_prioridade = sorted(contagem, key=lambda p: -contagem[p])

        queries: List[str] = []

        def _adicionar_todas(candidatas: List[str]) -> None:
            for query in candidatas:
                if query not in queries and len(queries) < MAX_PALAVRAS_CHAVE_PESQUISA:
                    queries.append(query)

        for vocabulario in (TERMOS_VISUAIS_PT_EN, CONCEITOS_CONTEXTUAIS_PT_EN):
            for palavra in palavras_por_prioridade:
                chave = _chave_no_vocabulario(palavra, vocabulario)
                if chave:
                    _adicionar_todas(vocabulario[chave])
        return queries
