"""Geração de queries visuais de busca a partir do texto do roteiro."""

import re
from typing import Dict, List

from services.media.constantes import MAX_PALAVRAS_CHAVE_PESQUISA, PEXELS_MIN_PALAVRA_LEN, PEXELS_PALAVRAS_ABSTRATAS, STOPWORDS_PESQUISA, _normalizar_termo_visual
from services.media.vocabulario import CONCEITOS_CONTEXTUAIS_PT_EN, PEXELS_QUERIES_FALLBACK_GENERICAS, TERMOS_VISUAIS_PT_EN


class PexelsQueriesMixin:
    """Geração determinística de queries por dicionário."""

    # --- queries visuais (Fase 2, refinado na Fase 2.1) --------------------
    def _gerar_queries_visuais(self, texto: str) -> List[str]:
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
        """
        contagem: Dict[str, int] = {}
        ordem_primeira_ocorrencia: List[str] = []
        for palavra in re.findall(r"[A-Za-zÀ-ÿ]+", texto):
            normalizada = _normalizar_termo_visual(palavra)
            if (
                len(normalizada) < PEXELS_MIN_PALAVRA_LEN
                or normalizada in STOPWORDS_PESQUISA
                or normalizada in PEXELS_PALAVRAS_ABSTRATAS
            ):
                continue
            if normalizada not in contagem:
                ordem_primeira_ocorrencia.append(normalizada)
            contagem[normalizada] = contagem.get(normalizada, 0) + 1

        # Ordena por frequência (desc) e, em empate, pela ordem de
        # primeira aparição no texto — só usado para desempatar QUAL
        # entidade/conceito entra primeiro quando o trecho tem mais
        # candidatos do que cabe em MAX_PALAVRAS_CHAVE_PESQUISA.
        palavras_por_prioridade = sorted(
            contagem.keys(),
            key=lambda p: (-contagem[p], ordem_primeira_ocorrencia.index(p)),
        )

        queries: List[str] = []
        vistas: set = set()

        def _adicionar_todas(candidatas: List[str]) -> None:
            for query in candidatas:
                if query not in vistas and len(queries) < MAX_PALAVRAS_CHAVE_PESQUISA:
                    vistas.add(query)
                    queries.append(query)

        # 1ª camada — entidades nomeadas conhecidas (a mais específica: um
        # animal/objeto/planeta identificado explicitamente no texto).
        for palavra in palavras_por_prioridade:
            if len(queries) >= MAX_PALAVRAS_CHAVE_PESQUISA:
                break
            if palavra in TERMOS_VISUAIS_PT_EN:
                _adicionar_todas(TERMOS_VISUAIS_PT_EN[palavra])

        # 2ª camada (Fase 2.1) — conceito/contexto: sem entidade nomeada
        # específica, mas com uma palavra-gatilho (substantivo genérico,
        # qualificador ou ação) que já descreve um conceito visual.
        for palavra in palavras_por_prioridade:
            if len(queries) >= MAX_PALAVRAS_CHAVE_PESQUISA:
                break
            if palavra in CONCEITOS_CONTEXTUAIS_PT_EN:
                _adicionar_todas(CONCEITOS_CONTEXTUAIS_PT_EN[palavra])

        # 3ª camada — nada no texto bateu em nenhum dos dois dicionários:
        # fallback genérico já composto em inglês, nunca uma palavra crua.
        if not queries:
            _adicionar_todas(PEXELS_QUERIES_FALLBACK_GENERICAS)
            print(f"   [FALLBACK GENERICO] nenhuma query especifica; usando {queries}")

        return queries
