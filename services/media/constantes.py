"""Constantes de configuração da biblioteca de mídia (B-roll, Pexels, local, cache)."""

import os
import re
import unicodedata
from typing import Tuple


ASPECT_RATIO: float = 9 / 16
VIDEO_FUNDO_PATH: str = "fundo.mp4"
PALAVRAS_INSEPARAVEIS = {
    "o", "a", "os", "as", "um", "uma", "uns", "umas",
    "do", "da", "dos", "das", "no", "na", "nos", "nas",
    "ao", "aos", "pelo", "pela", "pelos", "pelas",
    "num", "numa", "nesse", "nessa", "neste", "nesta",
    "desse", "dessa", "deste", "desta", "de", "em", "com", "sem",
}


def _normalizar_termo_visual(palavra: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", palavra).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]", "", sem_acento.lower())

# --- B-roll contextual por trecho (Fase 2) ---
# Cada trecho de B-roll (ver BROLL_SEGMENTO_DURACAO_ALVO acima) busca
# candidatos com base no texto REALMENTE narrado NAQUELE trecho (não o

# roteiro inteiro) — ver `_texto_do_segmento()` / `_selecionar_broll_por_segmento()`.
BROLL_CANDIDATOS_POR_TRECHO_ALVO: int = 3  # candidatos pontuados o bastante para parar de buscar mais queries
BROLL_MAX_QUERIES_POR_TRECHO: int = 4  # cascata de queries tentadas por trecho antes de desistir (item 19: limite de requests)
# Pesos do score de cada candidato (soma 1.0) — ver `_pontuar_candidato_broll()`.
BROLL_PESO_RELEVANCIA: float = 0.50   # posição da query na cascata (a 1ª query é a mais específica ao trecho)
BROLL_PESO_QUALIDADE: float = 0.20    # resolução do arquivo de vídeo
BROLL_PESO_ORIENTACAO: float = 0.15   # proximidade do aspect ratio de origem com 9:16
BROLL_PESO_DURACAO: float = 0.10      # folga confortável entre a duração do vídeo e a do trecho
BROLL_PESO_DIVERSIDADE: float = 0.05  # penalidade leve (não eliminatória) se o vídeo já foi usado neste Short
# Limiar de relevância (score 0-100): candidato abaixo dele é rejeitado e o trecho cai no fundo neutro.
# O fator técnico (qualidade+orientação+duração+diversidade) vale no máximo 50 pontos, então com 40
# um candidato só passa se a relevância da query contribuir de verdade (>= ~0.2 de 1.0 mesmo com
# arquivo perfeito; ~0.5+ com arquivo mediano). Candidato de query genérica é rejeitado à parte.
BROLL_SCORE_MINIMO: float = 40.0
VERSAO_ARQUIVOS_ESTADO: int = 1  # esquema de media_history.json e cache/pexels/metadata.json
PEXELS_LICENCA: str = "Pexels License"
MEDIA_FALLBACKS_TAMANHO: int = 50  # quantos registros de fallback guardar

# --- Biblioteca de mídia (MediaManager) ---
MEDIA_VIDEOS_DIR: str = os.path.join("assets", "videos")  # pode ter subpastas por tema (minecraft/, parkour/, ...)
MEDIA_IMAGENS_DIR: str = os.path.join("assets", "imagens")
MEDIA_EXTENSOES_VIDEO = {".mp4", ".mov", ".mkv", ".webm"}
MEDIA_EXTENSOES_IMAGEM = {".jpg", ".jpeg", ".png", ".webp"}
MEDIA_VIDEO_DURACAO_MINIMA: float = 5.0  # segundos; vídeos mais curtos são ignorados
MEDIA_RESOLUCAO_MINIMA_MENOR_LADO: int = 480  # px; ignora vídeos com o menor lado (largura OU altura) abaixo disso
MEDIA_HISTORICO_PATH: str = "media_history.json"  # últimas mídias usadas, para não repetir
MEDIA_HISTORICO_TAMANHO: int = 10  # quantos últimos usados guardar/evitar repetir
MEDIA_MAX_TENTATIVAS: int = 3  # quantos arquivos diferentes tentar antes de desistir

# --- Provedor remoto: Pexels (opcional — só ativa se PEXELS_API_KEY existir) ---
# A chave NUNCA fica no código: só é lida da variável de ambiente abaixo.
PEXELS_API_KEY_ENV_VAR: str = "PEXELS_API_KEY"
# Rota nova; /videos/ será descontinuada (docs da API Pexels, 2026-12).
PEXELS_API_URL: str = "https://api.pexels.com/v1/videos/search"
PEXELS_MAX_RESULTS: int = 15  # quantos resultados pedir na busca (antes de filtrar/baixar)
PEXELS_MAX_DOWNLOADS: int = 15  # teto global de downloads novos por execução
PEXELS_MAX_DOWNLOADS_POR_TRECHO: int = 2  # evita consumir a cota em um único trecho contextual
PEXELS_MIN_DOWNLOADS_DESEJADOS: int = 4
PEXELS_TIMEOUT_SECONDS: float = 15.0  # por requisição (busca OU download de 1 arquivo)
PEXELS_ORIENTACAO: str = "landscape"  # priorizamos 16:9, cortado depois para 9:16 no pipeline
PEXELS_FPS_PREFERIDO: int = 30
PEXELS_RESOLUCAO_PREFERIDA: Tuple[int, int] = (1920, 1080)
MIN_WIDTH: int = 1280  # ignora automaticamente vídeos com resolução menor que essa
# User-Agent "de navegador" enviado em toda requisição ao Pexels (busca E
# download). O Pexels roda atrás de Cloudflare, e o Cloudflare bloqueia por
# assinatura de bot (HTTP 403, corpo "error code: 1010") requisições sem um
# User-Agent — ou com o default do urllib ("Python-urllib/3.x"), que é um
# dos assinantes mais reconhecidos como automação. A API Key sendo válida
# não evita esse bloqueio: ele acontece ANTES da chave ser sequer avaliada
# pela API do Pexels, na camada de Cloudflare. Nenhuma outra informação de
# identificação é necessária — só um UA que não bata com um cliente HTTP de
# biblioteca "cru".
PEXELS_USER_AGENT: str = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
CACHE_DIR: str = os.path.join("cache", "pexels")
CACHE_METADATA_PATH: str = os.path.join(CACHE_DIR, "metadata.json")
CACHE_TTL_HOURS: float = 24.0  # depois disso, o cache expira e pode baixar de novo
MAX_PALAVRAS_CHAVE_PESQUISA: int = 4  # quantas palavras-chave extrair do roteiro
PEXELS_MIN_PALAVRA_LEN: int = 4  # ignora palavras menores que isso na extração de palavras-chave

# Palavras ignoradas na extração de palavras-chave de busca do
# PexelsMediaProvider (seção 0): além dos artigos/preposições de
# PALAVRAS_INSEPARAVEIS, inclui verbos auxiliares, pronomes e conectivos
# comuns que não ajudam a descrever visualmente o roteiro. Comparação
# sempre feita com a palavra já normalizada (sem acento, minúscula).
STOPWORDS_PESQUISA = PALAVRAS_INSEPARAVEIS | {
    "que", "para", "mas", "por", "sao", "foi", "ser", "estar", "esta",
    "este", "essa", "esse", "isso", "aquilo", "aquele", "aquela",
    "ele", "ela", "eles", "elas", "voce", "nao", "sim", "quando", "onde",
    "como", "porque", "porem", "tambem", "ja", "ainda", "so", "apenas",
    "cada", "todo", "toda", "todos", "todas", "outro", "outra", "outros",
    "outras", "seu", "sua", "seus", "suas", "meu", "minha", "meus",
    "minhas", "tem", "tinha", "vai", "vou", "pode", "podem", "havia",
    "houve", "muito", "muita", "muitos", "muitas", "mais", "menos",
    "entre", "sobre", "apos", "antes", "depois", "assim", "entao",
    "qual", "quais", "quem", "isto", "estes", "estas", "aqueles",
    "aquelas", "haver", "fazer", "fez", "fazem",
}

# Palavras adicionais, além de STOPWORDS_PESQUISA, ignoradas SÓ na geração
# de queries visuais do Pexels (Fase 3): quantidades, comparativos e
# unidades. Gramaticalmente são substantivos/adjetivos válidos (por isso
# não entram em STOPWORDS_PESQUISA, usada também para outros fins), mas
# não têm nenhum valor de busca visual — "anos", "milhoes", "maior" não
# correspondem a nenhuma imagem/vídeo de estoque específico. Comparação
# sempre feita com a palavra já normalizada (sem acento, minúscula).
PEXELS_PALAVRAS_ABSTRATAS = {
    "ano", "anos", "vez", "vezes", "bilhao", "bilhoes", "milhao", "milhoes",
    "mil", "recorde", "maior", "menor", "melhor", "pior", "primeiro",
    "primeira", "ultimo", "ultima", "gigante", "minusculo", "enorme",
    "imenso", "pequeno", "grande", "metro", "metros", "quilometro",
    "quilometros", "centimetro", "centimetros", "quilo", "quilos", "grama",
    "gramas", "tonelada", "toneladas", "grau", "graus", "porcento",
    "percentual", "segundo", "segundos", "minuto", "minutos", "hora",
    "horas", "dia", "dias", "mes", "meses", "seculo", "seculos", "vezes",
}
