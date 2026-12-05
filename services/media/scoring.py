"""Pontuação de relevância/qualidade de candidatos de B-roll do Pexels."""

from typing import Dict, Optional

from services.media.constantes import ASPECT_RATIO, BROLL_PESO_DIVERSIDADE, BROLL_PESO_DURACAO, BROLL_PESO_ORIENTACAO, BROLL_PESO_QUALIDADE, BROLL_PESO_RELEVANCIA, PEXELS_RESOLUCAO_PREFERIDA


def _componentes_score_candidato_broll(
    video: dict,
    arquivo: dict,
    indice_query: int,
    total_queries: int,
    duracao_alvo: float,
    ja_usados: Optional[set] = None,
) -> Dict[str, float]:
    """Calcula os 5 fatores (0.0-1.0 cada) usados por
    `_pontuar_candidato_broll()`, sem combiná-los em score final. Extraído
    como função própria (Fase 2.1.1, item 3 — diagnóstico) só para que o
    log de diagnóstico possa mostrar a composição do score de cada
    candidato (relevância/qualidade/orientação/duração/diversidade)
    sem duplicar a lógica de cálculo — `_pontuar_candidato_broll()` chama
    esta função e só faz a soma ponderada. Nenhuma mudança de
    comportamento/matemática: mesmos fatores, mesmas fórmulas."""
    ja_usados = ja_usados or set()

    # --- relevância: 1.0 na 1ª query, decaindo linearmente até perto de 0 ---
    relevancia = 1.0 - (indice_query / max(1, total_queries))

    # --- qualidade: resolução do arquivo vs a preferida ---
    largura_arquivo = arquivo.get("width") or 0
    largura_preferida = PEXELS_RESOLUCAO_PREFERIDA[0]
    qualidade = min(1.0, largura_arquivo / largura_preferida) if largura_preferida else 0.0

    # --- orientação: aspect ratio de origem vs 9:16 (ASPECT_RATIO) ---
    largura_video = video.get("width") or 0
    altura_video = video.get("height") or 0
    if largura_video and altura_video:
        aspect_origem = largura_video / altura_video
        # distância normalizada: 0 = exatamente 9:16, 1 = o mais distante
        # que consideramos plausível (bem quadrado ou bem panorâmico).
        distancia = abs(aspect_origem - ASPECT_RATIO) / ASPECT_RATIO
        orientacao = max(0.0, 1.0 - min(distancia, 1.5) / 1.5)
    else:
        orientacao = 0.5  # sem informação de aspect ratio — nem penaliza nem beneficia

    # --- duração: folga confortável sobre o trecho, sem exagero ---
    duracao_video = video.get("duration") or 0
    if duracao_alvo > 0 and duracao_video > 0:
        folga = duracao_video / duracao_alvo
        if folga < 1.0:
            duracao_score = 0.0  # não deveria acontecer (já filtrado antes), mas nunca pontua acima do alvo
        elif folga <= 3.0:
            duracao_score = (folga - 1.0) / 2.0  # cresce suavemente até 3x a duração do trecho
        else:
            duracao_score = 1.0 - min((folga - 3.0) / 10.0, 0.5)  # vídeos MUITO mais longos perdem um pouco de pontos
    else:
        duracao_score = 0.5

    # --- diversidade: penaliza (não zera) reuso dentro do mesmo Short ---
    video_id = str(video.get("id"))
    diversidade = 0.0 if video_id in ja_usados else 1.0

    return {
        "relevancia": relevancia,
        "qualidade": qualidade,
        "orientacao": orientacao,
        "duracao": duracao_score,
        "diversidade": diversidade,
    }


def _pontuar_candidato_broll(
    video: dict,
    arquivo: dict,
    indice_query: int,
    total_queries: int,
    duracao_alvo: float,
    ja_usados: Optional[set] = None,
) -> float:
    """Pontua (0-100) um candidato de B-roll do Pexels para um trecho
    específico (Fase 2). Combina 5 fatores com pesos fixos (soma 1.0,
    ver `BROLL_PESO_*`):

    - Relevância (50%): posição da query que encontrou o vídeo na cascata
      gerada por `_gerar_queries_visuais()` — a 1ª query é sempre a mais
      específica ao trecho (dicionário visual PT->EN), então um resultado
      da 1ª query pontua mais que um da 4ª.
    - Qualidade (20%): resolução do arquivo de vídeo escolhido
      (`_escolher_arquivo()`), normalizada contra `PEXELS_RESOLUCAO_PREFERIDA`.
    - Orientação (15%): proximidade do aspect ratio de ORIGEM do vídeo
      com 9:16 — vídeos já verticais pontuam mais, mas um horizontal bom
      ainda pontua razoavelmente (nunca é descartado só por isso; o
      pipeline já sabe cortar/zoom para vertical).
    - Duração (10%): favorece vídeos com folga confortável sobre a
      duração do trecho (nem curtos demais — já filtrados antes por
      `MEDIA_VIDEO_DURACAO_MINIMA` — nem desproporcionalmente longos).
    - Diversidade (5%): penalidade leve (não eliminatória) se este vídeo
      já foi usado em outro trecho do MESMO Short — dá preferência a
      variedade sem nunca escolher um candidato irrelevante só para
      evitar repetição (item 10 da Fase 2: "é melhor reutilizar um vídeo
      bom do que usar um vídeo completamente irrelevante").

    Pura e sem I/O — testável isoladamente com dicts feitos à mão.
    """
    c = _componentes_score_candidato_broll(
        video, arquivo, indice_query, total_queries, duracao_alvo, ja_usados
    )
    score = (
        BROLL_PESO_RELEVANCIA * c["relevancia"]
        + BROLL_PESO_QUALIDADE * c["qualidade"]
        + BROLL_PESO_ORIENTACAO * c["orientacao"]
        + BROLL_PESO_DURACAO * c["duracao"]
        + BROLL_PESO_DIVERSIDADE * c["diversidade"]
    )
    return round(score * 100, 2)
