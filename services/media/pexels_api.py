"""Provider Pexels: busca HTTP, download e seleção contextual de vídeos."""

import json
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from functools import wraps
from typing import Dict, List, Optional, Tuple

from models.media import MediaItem
from services.media.base import MediaProvider, _validar_arquivo_video
from services.media.constantes import BROLL_CANDIDATOS_POR_TRECHO_ALVO, BROLL_MAX_QUERIES_POR_TRECHO, BROLL_SCORE_MINIMO, CACHE_DIR, CACHE_METADATA_PATH, MEDIA_VIDEO_DURACAO_MINIMA, MIN_WIDTH, PEXELS_API_URL, PEXELS_FPS_PREFERIDO, PEXELS_MAX_DOWNLOADS, PEXELS_MAX_DOWNLOADS_POR_TRECHO, PEXELS_MAX_RESULTS, PEXELS_MIN_DOWNLOADS_DESEJADOS, PEXELS_ORIENTACAO, PEXELS_ORIENTACAO_FALLBACK, PEXELS_RESOLUCAO_PREFERIDA, PEXELS_TIMEOUT_SECONDS, PEXELS_USER_AGENT
from services.media.pexels_cache import PexelsCacheMixin
from services.media.queries import PexelsQueriesMixin
from services.media.scoring import _componentes_score_candidato_broll, _pontuar_candidato_broll
from services.media.vocabulario import PEXELS_QUERIES_FALLBACK_GENERICAS


def _duracoes_render(provider) -> Dict[str, float]:
    duracoes = getattr(provider, "_duracoes_render_s", None)
    if not isinstance(duracoes, dict):
        duracoes = {"busca_selecao_pexels": 0.0, "download_clipes": 0.0}
        provider._duracoes_render_s = duracoes
    return duracoes


def _medir_subetapa_render(chave: str, excluir_downloads: bool = False):
    def decorar(func):
        @wraps(func)
        def wrapper(self, *args, **kwargs):
            duracoes = _duracoes_render(self)
            downloads_antes = duracoes["download_clipes"]
            inicio = time.perf_counter()
            try:
                return func(self, *args, **kwargs)
            finally:
                duracao = time.perf_counter() - inicio
                if excluir_downloads:
                    duracao -= duracoes["download_clipes"] - downloads_antes
                duracoes[chave] += max(0.0, duracao)

        return wrapper

    return decorar


class PexelsMediaProvider(PexelsCacheMixin, PexelsQueriesMixin, MediaProvider):
    """Provider remoto: busca, baixa e cacheia vídeos do banco Pexels a
    partir de palavras-chave extraídas do roteiro. Usa SOMENTE a API
    oficial (`PEXELS_API_URL`) via `urllib` (stdlib) — sem scraping, sem
    Selenium, sem Playwright, sem navegador, sem dependência nova.

    Responsabilidade única: entregar `MediaItem`s de vídeos já baixados e
    prontos para uso. Cache, expiração (`CACHE_TTL_HOURS`) e limite de
    downloads por execução (`PEXELS_MAX_DOWNLOADS`) ficam inteiramente
    aqui dentro — o resto do projeto não sabe (nem precisa saber) que os
    arquivos vieram da internet.

    A API Key NUNCA fica no código: só é aceita via parâmetro no
    construtor, e quem monta o provider (`_criar_media_manager()`, mais
    abaixo) só a lê de `os.environ[PEXELS_API_KEY_ENV_VAR]`.
    """

    def __init__(
        self,
        api_key: str,
        cache_dir: str = CACHE_DIR,
        metadata_path: str = CACHE_METADATA_PATH,
    ) -> None:
        self.api_key = api_key
        self.cache_dir = cache_dir
        self.metadata_path = metadata_path
        os.makedirs(self.cache_dir, exist_ok=True)
        self._metadata: Dict[str, dict] = self._carregar_metadata()
        # Diagnóstico seguro (Fase 2): confirma que a Secret chegou até
        # aqui e informa só o TAMANHO dela — nunca o valor. Ajuda a
        # distinguir rapidamente "a key nem chegou no ambiente" de "a key
        # chegou mas foi rejeitada pela API" só olhando o log.
        print(
            f"🔑 Pexels: API key presente (comprimento: {len(self.api_key) if self.api_key else 0} "
            f"caracteres)."
        )
        # Blacklist em memória, válida só para esta execução (não é
        # persistida): guarda os IDs de vídeos descartados por
        # `descartar()` (ex.: passaram na validação mas falharam de
        # verdade na renderização), para que um retry na mesma execução
        # não busque/baixe o mesmo vídeo de novo — sem isso, como
        # `descartar()` remove a entrada do metadata, o vídeo deixaria de
        # ser reconhecido como "já visto" e poderia ser rebaixado e
        # escolhido de novo no mesmo `escolher_fundo_e_criar_video()`.
        self._rejeitados_nesta_execucao: set = set()
        # Fase 2 (B-roll contextual): cache de resultados de busca EM
        # MEMÓRIA, válido só durante esta execução — se duas cenas do
        # mesmo Short gerarem a mesma query (comum: "saturn" pode
        # aparecer na cascata de mais de um trecho), a segunda NUNCA
        # dispara uma nova requisição HTTP, só reaproveita a lista já
        # obtida. Chave = (query, orientação); valor = lista de vídeos crus
        # retornados pela API (ou lista vazia, se a busca falhou — também
        # cacheado para evitar repetir a mesma combinação nesta execução).
        self._cache_busca_execucao: Dict[Tuple[str, str], List[dict]] = {}
        self.fallback_landscape_searches: int = 0
        self.scene_query_searches: int = 0
        self.dictionary_fallback_searches: int = 0
        # Contador de downloads efetivos nesta execução, compartilhado
        # entre o fluxo antigo (`listar_videos`) e o novo por-trecho
        # (`listar_videos_contextual`) — item 19 da Fase 2: nunca deixa o
        # total de downloads da execução (não só de uma chamada isolada)
        # ultrapassar `PEXELS_MAX_DOWNLOADS`.
        self._downloads_nesta_execucao: int = 0
        self._duracoes_render_s = {"busca_selecao_pexels": 0.0, "download_clipes": 0.0}

    # --- busca / download ---------------------------------------------------
    def _ler_corpo_erro(self, err: "urllib.error.HTTPError") -> str:
        """Lê o corpo de uma resposta de erro HTTP com segurança (nunca
        levanta exceção — usado só para diagnóstico)."""
        try:
            bruto = err.read()
            return bruto.decode("utf-8", errors="replace") if bruto else ""
        except Exception:
            return ""

    def _sanitizar_corpo_erro(self, corpo: str, tamanho_max: int = 300) -> str:
        """Trunca e remove QUALQUER ocorrência da API key do corpo de erro
        antes de logar (defesa extra: mesmo que um proxy/CDN ecoasse a URL
        completa de volta no corpo, a key nunca vai parar no log)."""
        if not corpo:
            return "(corpo vazio)"
        sanitizado = corpo.replace(self.api_key, "***") if self.api_key else corpo
        sanitizado = " ".join(sanitizado.split())  # colapsa quebras de linha/espaços em excesso
        if len(sanitizado) > tamanho_max:
            sanitizado = sanitizado[:tamanho_max] + "…"
        return sanitizado

    def _log_diagnostico_erro(self, query: str, status: int, corpo_erro: str) -> None:
        """Log de diagnóstico seguro para falhas do Pexels (Fase 2): NUNCA
        imprime a API key nem qualquer header — só metadados úteis para
        depuração (presença/tamanho da key, endpoint, método, status HTTP
        e um corpo de erro sanitizado)."""
        print(
            f"🔎 Pexels diagnóstico: query='{query}' metodo=GET endpoint={PEXELS_API_URL} "
            f"status={status} chave_presente={bool(self.api_key)} "
            f"chave_tamanho={len(self.api_key) if self.api_key else 0} "
            f"corpo={self._sanitizar_corpo_erro(corpo_erro)}"
        )

    def _buscar(self, query: str, orientation: str = PEXELS_ORIENTACAO) -> List[dict]:
        """Consulta a API oficial do Pexels (GET /videos/search com header
        `Authorization: <key>`, sem prefixo "Bearer" — formato exigido pela
        API do Pexels). Erros de rede/HTTP/JSON viram RuntimeError com
        prefixo "❌ Pexels: ..." — capturados por `listar_videos()`, que
        segue para a próxima query em vez de interromper a busca inteira
        por causa de uma falha pontual (Fase 8: o pipeline nunca quebra só
        por causa do Pexels).

        Trata separadamente 401 (key inválida), 403 (acesso negado — key
        revogada/conta suspensa/plano insuficiente, não é rede), 429
        (limite de requisições excedido), 5xx (erro do lado do Pexels,
        provavelmente temporário), timeout/indisponibilidade de rede, e
        resposta com JSON inválido — cada caso com uma mensagem específica
        que já aponta a causa mais provável, em vez de um "falhou (HTTP
        xxx)" genérico para tudo.
        """
        parametros = urllib.parse.urlencode(
            {"query": query, "per_page": PEXELS_MAX_RESULTS, "orientation": orientation}
        )
        url = f"{PEXELS_API_URL}?{parametros}"
        requisicao = urllib.request.Request(
            url,
            headers={
                "Authorization": self.api_key,
                # Sem isso, o Cloudflare na frente do Pexels bloqueia a
                # requisição com HTTP 403 / "error code: 1010" ANTES mesmo
                # de a API Key ser avaliada — ver comentário de
                # `PEXELS_USER_AGENT` acima.
                "User-Agent": PEXELS_USER_AGENT,
            },
        )

        try:
            with urllib.request.urlopen(requisicao, timeout=PEXELS_TIMEOUT_SECONDS) as resposta:
                # Defensivo: em produção `resposta` sempre tem `.status`
                # (http.client.HTTPResponse), mas dublês de teste minimalistas
                # (ver `test_pexels_broll.py`) podem não implementar nem
                # `.status` nem `.getcode()` — nesse caso só não sabemos o
                # código (assumimos 200, já que não houve HTTPError) em vez
                # de quebrar a chamada.
                status_code = getattr(resposta, "status", None)
                if status_code is None and hasattr(resposta, "getcode"):
                    status_code = resposta.getcode()
                if status_code is None:
                    status_code = 200
                corpo_bruto = resposta.read().decode("utf-8")
        except urllib.error.HTTPError as err:
            corpo_erro = self._ler_corpo_erro(err)
            self._log_diagnostico_erro(query, err.code, corpo_erro)
            if err.code == 401:
                raise RuntimeError(
                    "❌ Pexels: API Key inválida (HTTP 401). Confirme o valor "
                    "da Secret PEXELS_API_KEY no GitHub."
                ) from err
            if err.code == 403:
                if "error code: 1010" in corpo_erro.lower():
                    raise RuntimeError(
                        f"❌ Pexels: bloqueado pelo Cloudflare (HTTP 403, "
                        f"'error code: 1010') na busca por '{query}'. Isso é um "
                        f"bloqueio por assinatura de cliente HTTP/bot, ANTES da "
                        f"API Key ser avaliada — não costuma indicar chave "
                        f"inválida nem conta suspensa. Se isso persistir mesmo "
                        f"com um User-Agent de navegador definido, o IP do "
                        f"runner (ex.: datacenter do GitHub Actions) pode estar "
                        f"numa faixa bloqueada pelo Cloudflare do Pexels; nesse "
                        f"caso não há correção possível só por código."
                    ) from err
                raise RuntimeError(
                    f"❌ Pexels: acesso negado (HTTP 403) na busca por '{query}'. "
                    f"Normalmente indica API Key inválida/revogada, conta "
                    f"suspensa ou sem plano ativo — não costuma ser um problema "
                    f"de rede. Confirme a Secret e o status da conta em "
                    f"pexels.com/api."
                ) from err
            if err.code == 429:
                raise RuntimeError(
                    f"❌ Pexels: limite de requisições excedido (HTTP 429) na "
                    f"busca por '{query}'. A cota da API (mensal/por hora) foi "
                    f"atingida."
                ) from err
            if 500 <= err.code < 600:
                raise RuntimeError(
                    f"❌ Pexels: erro no servidor do Pexels (HTTP {err.code}) na "
                    f"busca por '{query}'; provavelmente temporário."
                ) from err
            raise RuntimeError(f"❌ Pexels: busca por '{query}' falhou (HTTP {err.code}).") from err
        except (urllib.error.URLError, socket.timeout) as err:
            raise RuntimeError(f"❌ Pexels: indisponível/timeout na busca por '{query}' ({err}).") from err

        try:
            dados = json.loads(corpo_bruto)
        except json.JSONDecodeError as err:
            raise RuntimeError(
                f"❌ Pexels: resposta JSON inválida na busca por '{query}' ({err})."
            ) from err

        if not isinstance(dados, dict):
            raise RuntimeError(
                f"❌ Pexels: resposta inesperada (não é um objeto JSON) na busca por '{query}'."
            )

        videos = dados.get("videos", [])
        # Diagnóstico (Fase 2.1.1, item 2/4): distingue "API respondeu 200
        # mas devolveu 0 resultados" (Caso A do diagnóstico) de qualquer
        # eliminação POSTERIOR feita pelo nosso próprio pipeline (filtros,
        # download, cache — Casos B/C/D), que é logada mais adiante em
        # `_buscar_com_fallback_de_queries()`. Sem esta linha, as duas
        # situações eram indistinguíveis no log.
        print(f"   📡 Pexels API: HTTP={status_code} resultados_recebidos={len(videos)}")
        return videos

    def _buscar_cacheado(self, query: str, orientation: str) -> List[dict]:
        """Reaproveita a busca somente quando query e orientação coincidem."""
        chave = (query, orientation)
        resultados = self._cache_busca_execucao.get(chave)
        if resultados is None:
            print(f"   🌐 Cache MISS — consultando Pexels ({orientation})")
            try:
                resultados = self._buscar(query, orientation)
            except RuntimeError as err:
                print(f"⚠️ {err}")
                resultados = []
            self._cache_busca_execucao[chave] = resultados
        else:
            print(
                f"   🗄️ Cache HIT — busca {orientation} "
                f"(reaproveitando {len(resultados)} resultado(s) já obtidos nesta execução)"
            )
        return resultados

    def _escolher_arquivo(self, video: dict) -> Optional[dict]:
        """Entre os `video_files` de um resultado do Pexels, escolhe o que
        melhor atende resolução mínima (MIN_WIDTH), priorizando fps e
        largura preferidos (PEXELS_FPS_PREFERIDO / PEXELS_RESOLUCAO_PREFERIDA).
        Ignora automaticamente qualquer arquivo com largura insuficiente."""
        candidatos = [
            arquivo
            for arquivo in video.get("video_files", [])
            if arquivo.get("width") and arquivo["width"] >= MIN_WIDTH
        ]
        if not candidatos:
            return None

        def pontuacao(arquivo: dict) -> Tuple[bool, bool, int]:
            return (
                arquivo.get("fps") == PEXELS_FPS_PREFERIDO,
                arquivo.get("width") == PEXELS_RESOLUCAO_PREFERIDA[0],
                arquivo.get("width", 0),
            )

        return max(candidatos, key=pontuacao)

    @_medir_subetapa_render("download_clipes")
    def _baixar_arquivo(self, url: str, destino: str) -> bool:
        """Baixa para um arquivo temporário `.part` e só promove para o
        destino final (`os.replace`, atômico) se o download terminar sem
        erro e com conteúdo não vazio — protege contra downloads
        interrompidos deixarem um `.mp4` corrompido no cache."""
        temporario = destino + ".part"
        try:
            # Mesmo User-Agent da busca: os arquivos de vídeo do Pexels são
            # servidos por um CDN (não necessariamente o mesmo domínio da
            # API), mas também pode estar atrás de proteção anti-bot — mais
            # seguro sempre identificar como um navegador aqui também.
            requisicao = urllib.request.Request(url, headers={"User-Agent": PEXELS_USER_AGENT})
            with urllib.request.urlopen(requisicao, timeout=PEXELS_TIMEOUT_SECONDS) as resposta:
                with open(temporario, "wb") as arquivo_saida:
                    while True:
                        bloco = resposta.read(1024 * 1024)
                        if not bloco:
                            break
                        arquivo_saida.write(bloco)
        except (urllib.error.URLError, urllib.error.HTTPError, socket.timeout, OSError) as err:
            print(f"⚠️ Pexels: falha ao baixar '{url}' ({err}).")
            if os.path.exists(temporario):
                os.remove(temporario)
            return False

        if os.path.getsize(temporario) == 0:
            os.remove(temporario)
            return False

        os.replace(temporario, destino)
        return True

    # --- interface MediaProvider -----------------------------------------
    @_medir_subetapa_render("busca_selecao_pexels", excluir_downloads=True)
    def listar_videos(self, contexto: Optional[str] = None) -> List[MediaItem]:
        """Fluxo: reaproveita cache válido primeiro (evita gastar
        quota/banda à toa); só busca/baixa mais se ainda faltar para
        `PEXELS_MIN_DOWNLOADS_DESEJADOS`. `contexto` é o roteiro — sem ele
        não há como gerar queries visuais, então devolve só o que já está
        em cache (podendo ser uma lista vazia, o que faz o MediaManager
        cair para o fallback local).

        Orçamento (Fase 2.1.1 → correção B): o número de vídeos NOVOS
        baixados por esta chamada é limitado pelo orçamento RESIDUAL da
        execução inteira (`PEXELS_MAX_DOWNLOADS - self._downloads_nesta_execucao`),
        não mais por `PEXELS_MAX_DOWNLOADS` sozinho — este método pode ser
        chamado depois que o B-roll contextual por trecho já gastou parte
        (ou todo) o orçamento, e não deve gastar mais do que sobrou. Itens
        já em cache (`em_cache`) continuam de graça — não consomem
        orçamento nenhum, contam à parte."""
        em_cache = self._videos_em_cache_validos()
        if len(em_cache) >= PEXELS_MIN_DOWNLOADS_DESEJADOS:
            return em_cache

        if not contexto:
            return em_cache

        orcamento_restante = max(0, PEXELS_MAX_DOWNLOADS - self._downloads_nesta_execucao)
        if orcamento_restante <= 0:
            # Nada de orçamento sobrando — nem vale a pena consultar a API
            # (gastaria requisições à toa para candidatos que não
            # poderiam ser baixados de qualquer forma).
            return em_cache

        queries = self._gerar_queries_visuais(contexto)
        novos: List[MediaItem] = []

        for query in queries:
            if len(novos) >= orcamento_restante:
                break
            resultados = self._buscar_cacheado(query, PEXELS_ORIENTACAO)

            for video in resultados:
                if len(novos) >= orcamento_restante:
                    break

                duracao = video.get("duration", 0)
                if duracao < MEDIA_VIDEO_DURACAO_MINIMA:
                    continue  # ignora vídeos menores que a duração mínima

                video_id = str(video.get("id"))
                if video_id in self._rejeitados_nesta_execucao:
                    continue  # descartado por falha de renderização nesta mesma execução
                if video_id in self._metadata and self._cache_valido(self._metadata[video_id]):
                    continue  # já temos esse vídeo específico em cache

                arquivo = self._escolher_arquivo(video)
                if arquivo is None:
                    continue  # nenhum arquivo com resolução suficiente

                destino = os.path.join(self.cache_dir, f"{video_id}.mp4")
                if not self._baixar_arquivo(arquivo["link"], destino):
                    continue  # download quebrado/interrompido — já tratado e logado
                self._downloads_nesta_execucao += 1

                self._metadata[video_id] = {
                    "caminho": destino,
                    "baixado_em": time.time(),
                    "query": query,
                    "fonte": self._proveniencia(video),
                }
                novos.append(
                    MediaItem(
                        caminho=destino,
                        categoria=f"pexels/{query}",
                        tipo="video",
                        fonte=self._metadata[video_id]["fonte"],
                    )
                )

        if novos:
            self._salvar_metadata()

        return em_cache + novos

    # --- B-roll contextual por trecho (Fase 2) ------------------------------
    @_medir_subetapa_render("busca_selecao_pexels", excluir_downloads=True)
    def listar_videos_contextual(
        self,
        texto: str,
        duracao_alvo: float,
        ids_evitar: Optional[set] = None,
        contexto: str = "",
        consultas_visuais_en: Optional[List[str]] = None,
    ) -> List[MediaItem]:
        """Sobrescreve o hook default: gera uma cascata de queries a partir
        do texto REALMENTE narrado neste trecho (via `_gerar_queries_visuais`,
        já reaproveitado sem alteração — funciona para qualquer string, não
        só o roteiro inteiro) e devolve candidatos ORDENADOS por
        `_pontuar_candidato_broll` (melhor primeiro)."""
        if not texto:
            return []
        consultas_cena = []
        if isinstance(consultas_visuais_en, list) and len(consultas_visuais_en) == 2:
            normalizadas = [
                " ".join(query.split()) if isinstance(query, str) else ""
                for query in consultas_visuais_en
            ]
            if all(normalizadas) and all(len(query) <= 120 for query in normalizadas):
                consultas_cena = normalizadas

        consultas_dicionario = self._gerar_queries_visuais(
            texto, contexto=contexto
        )[:BROLL_MAX_QUERIES_POR_TRECHO]
        queries = []
        origens = []
        vistos = set()
        for origem, candidatas in (
            ("cena", consultas_cena),
            ("dicionario", consultas_dicionario),
        ):
            for query in candidatas:
                if query in vistos or len(queries) >= BROLL_MAX_QUERIES_POR_TRECHO:
                    continue
                vistos.add(query)
                queries.append(query)
                origens.append(origem)

        print("🎯 Queries semânticas:")
        for indice, query in enumerate(queries, start=1):
            print(f"   {indice}. {query} ({origens[indice - 1]})")
        itens = self._buscar_com_fallback_de_queries(
            queries, duracao_alvo, ids_evitar or set(), origens=origens
        )
        if itens:
            melhor = itens[0]
            print(f"🎯 Melhor candidato: {melhor.caminho} ({melhor.categoria})")
        else:
            print("⚠️ Nenhum candidato Pexels relevante para este trecho; usando fundo neutro.")
            motivo = getattr(self, "ultimo_motivo_rejeicao", None) or "sem resultados utilizáveis"
            self.registrar_fallback(texto, motivo)
        return itens

    def _buscar_com_fallback_de_queries(
        self,
        queries: List[str],
        duracao_alvo: float,
        ids_evitar: set,
        origens: Optional[List[str]] = None,
    ) -> List[MediaItem]:
        """Cascata de queries (item 6 da Fase 2): tenta a query mais
        específica primeiro; só desce para a próxima se ainda não achou
        `BROLL_CANDIDATOS_POR_TRECHO_ALVO` candidatos bons — nunca gasta
        mais buscas do que precisa (item 19: limite de requests). Resultado
        de cada query fica em `_cache_busca_execucao` (item 7: reutilizar
        resultados — compartilhado com `listar_videos()`), então duas
        cenas com queries iguais nunca disparam uma segunda requisição.

        Cada candidato é pontuado (`_pontuar_candidato_broll`, item 9) e a
        lista final volta ORDENADA por score decrescente — quem chama (o
        `MediaManager`) só precisa pegar o primeiro que passar na
        validação completa."""
        candidatos_pontuados: List[Tuple[float, dict, dict, str, str, int]] = []
        total_queries = max(1, len(queries))
        rejeitados_genericos = 0
        rejeitados_abaixo_limiar = 0
        self.ultimo_motivo_rejeicao = None
        ids_evitar_video = {
            os.path.splitext(os.path.basename(str(identificador)))[0]
            for identificador in ids_evitar
        }

        for indice_query, query in enumerate(queries):
            if len({c[3] for c in candidatos_pontuados}) >= BROLL_CANDIDATOS_POR_TRECHO_ALVO:
                break  # já tem candidatos suficientes; não gasta mais buscas

            origem = origens[indice_query] if origens and indice_query < len(origens) else "dicionario"
            if origem == "cena":
                self.scene_query_searches = getattr(self, "scene_query_searches", 0) + 1
            else:
                self.dictionary_fallback_searches = (
                    getattr(self, "dictionary_fallback_searches", 0) + 1
                )
            # --- Diagnóstico (Fase 2.1.1, itens 2/6): distingue cache HIT
            # (resultado desta query já obtido nesta execução, nenhuma
            # requisição nova) de cache MISS (vai consultar a API agora).
            # `_buscar()` já loga HTTP/resultados_recebidos no caso MISS.
            print(f"🔎 Pexels query: \"{query}\"")
            resultados = self._buscar_cacheado(query, PEXELS_ORIENTACAO)

            def avaliar_resultados(videos: List[dict]) -> Tuple[List[Tuple[float, dict, dict, str, str, int]], dict]:
                avaliados = []
                rejeitados = {
                    "duracao": 0,
                    "ja_descartado": 0,
                    "sem_arquivo": 0,
                    "genericos": 0,
                    "abaixo_limiar": 0,
                }
                for video in videos:
                    duracao = video.get("duration", 0)
                    if duracao < MEDIA_VIDEO_DURACAO_MINIMA:
                        rejeitados["duracao"] += 1
                        continue
                    video_id = str(video.get("id"))
                    if video_id in self._rejeitados_nesta_execucao:
                        rejeitados["ja_descartado"] += 1
                        continue
                    arquivo = self._escolher_arquivo(video)
                    if arquivo is None:
                        rejeitados["sem_arquivo"] += 1
                        continue
                    score = _pontuar_candidato_broll(
                        video, arquivo, indice_query, total_queries, duracao_alvo, ids_evitar_video
                    )
                    if query in PEXELS_QUERIES_FALLBACK_GENERICAS:
                        rejeitados["genericos"] += 1
                        continue
                    if score < BROLL_SCORE_MINIMO:
                        rejeitados["abaixo_limiar"] += 1
                        continue
                    avaliados.append((score, video, arquivo, video_id, query, indice_query))
                return avaliados, rejeitados

            candidatos_portrait, _ = avaliar_resultados(resultados)
            quantidade_portrait = len({candidato[3] for candidato in candidatos_portrait})
            if quantidade_portrait < BROLL_CANDIDATOS_POR_TRECHO_ALVO:
                self.fallback_landscape_searches = getattr(self, "fallback_landscape_searches", 0) + 1
                print(
                    f"↪ Pexels fallback landscape: query=\"{query}\" "
                    f"candidatos_portrait={quantidade_portrait}"
                )
                landscape = self._buscar_cacheado(query, PEXELS_ORIENTACAO_FALLBACK)
                ids_vistos = set()
                resultados_unidos = []
                for video in resultados + landscape:
                    video_id = video.get("id")
                    if video_id is not None and str(video_id) in ids_vistos:
                        continue
                    if video_id is not None:
                        ids_vistos.add(str(video_id))
                    resultados_unidos.append(video)
                resultados = resultados_unidos

            candidatos_da_query, rejeitados = avaliar_resultados(resultados)
            rejeitados_genericos += rejeitados["genericos"]
            rejeitados_abaixo_limiar += rejeitados["abaixo_limiar"]
            candidatos_pontuados.extend(candidatos_da_query)
            rejeitados_duracao = rejeitados["duracao"]
            rejeitados_ja_descartado = rejeitados["ja_descartado"]
            rejeitados_sem_arquivo_utilizavel = rejeitados["sem_arquivo"]
            validos_desta_query = len(candidatos_da_query)

            print(
                "   🔍 Processamento: "
                f"candidatos_examinados={len(resultados)} "
                f"rejeitados_por_duracao={rejeitados_duracao} "
                f"rejeitados_por_ja_descartado_nesta_execucao={rejeitados_ja_descartado} "
                f"rejeitados_por_ausencia_de_arquivo_utilizavel={rejeitados_sem_arquivo_utilizavel} "
                f"-> candidatos_validos={validos_desta_query}"
            )

        if rejeitados_genericos or rejeitados_abaixo_limiar:
            self.ultimo_motivo_rejeicao = (
                f"rejeitados_genericos={rejeitados_genericos} "
                f"rejeitados_abaixo_do_limiar({BROLL_SCORE_MINIMO:g})={rejeitados_abaixo_limiar}"
            )
            print(f"   🚫 Relevância: {self.ultimo_motivo_rejeicao}")

        candidatos_pontuados.sort(key=lambda item: item[0], reverse=True)

        # --- Diagnóstico (item 3): tabela de scores, mostrada sempre que
        # houver ao menos um candidato pontuado — ANTES da escolha final
        # (download/cache), para explicar por que cada um ganhou/perdeu.
        if candidatos_pontuados:
            print("📊 Candidatos Pexels (ordenados por score, melhor primeiro):")
            limite_exibicao = 20
            for posicao, (score, video, arquivo, video_id, query_origem, indice_q) in enumerate(
                candidatos_pontuados[:limite_exibicao], start=1
            ):
                c = _componentes_score_candidato_broll(
                    video,
                    arquivo,
                    indice_q,
                    total_queries,
                    duracao_alvo,
                    ids_evitar_video,
                )
                print(
                    f"   {posicao}. video_id={video_id} score={score:.1f} (query=\"{query_origem}\")"
                )
                print(
                    f"      relevância={c['relevancia']:.2f} qualidade={c['qualidade']:.2f} "
                    f"orientação={c['orientacao']:.2f} duração={c['duracao']:.2f} "
                    f"diversidade={c['diversidade']:.2f}"
                )
            if len(candidatos_pontuados) > limite_exibicao:
                print(f"   … e mais {len(candidatos_pontuados) - limite_exibicao} candidato(s) não exibido(s).")

        # --- Diagnóstico (itens 4/5/6/7): a partir daqui, candidatos
        # válidos podem ainda não virar `itens` por 3 motivos REAIS: já
        # apareceram via outra query (duplicado), o teto de downloads da
        # execução foi atingido, ou o download falhou. Cada um é contado
        # e logado separadamente, e cada item final indica sua fonte
        # (`fonte=cache` ou `fonte=api`) — sem isso, um caminho como
        # `cache/pexels/31541421.mp4` no log não permite saber se acabou
        # de ser baixado ou só reaproveitado.
        itens: List[MediaItem] = []
        vistos: set = set()
        duplicados_entre_queries = 0
        reutilizados_do_cache = 0
        baixados_agora = 0
        falhas_download = 0
        bloqueados_por_teto_download = 0
        bloqueados_por_teto_trecho = 0
        downloads_neste_trecho = 0

        for score, video, arquivo, video_id, query_origem, _indice_q in candidatos_pontuados:
            if video_id in vistos:
                duplicados_entre_queries += 1
                continue  # o mesmo vídeo pode ter sido encontrado por mais de uma query da cascata
            vistos.add(video_id)

            if video_id in self._metadata and self._cache_valido(self._metadata[video_id]):
                reutilizados_do_cache += 1
                print(f"🗄️ Cache HIT — vídeo já baixado (video_id={video_id}, fonte=cache)")
                itens.append(
                    MediaItem(
                        caminho=self._metadata[video_id]["caminho"],
                        categoria=f"pexels/score={score:.1f}/fonte=cache",
                        tipo="video",
                        pontuacao=score,
                        fonte=self._metadata[video_id].get("fonte"),
                    )
                )
                continue

            if self._downloads_nesta_execucao >= PEXELS_MAX_DOWNLOADS:
                bloqueados_por_teto_download += 1
                continue  # teto de downloads da execução (item 19) — mesmo com candidatos bons sobrando

            if downloads_neste_trecho >= PEXELS_MAX_DOWNLOADS_POR_TRECHO:
                bloqueados_por_teto_trecho += 1
                continue  # mantém os downloads novos deste trecho dentro do orçamento local

            print(f"⬇️ Download novo (video_id={video_id}, fonte=api, url={arquivo.get('link', '?')})")
            destino = os.path.join(self.cache_dir, f"{video_id}.mp4")
            downloads_neste_trecho += 1
            if not self._baixar_arquivo(arquivo["link"], destino):
                falhas_download += 1
                print(f"❌ Download falhou (video_id={video_id})")
                continue
            print(f"✅ Download OK (video_id={video_id})")
            self._downloads_nesta_execucao += 1
            baixados_agora += 1

            self._metadata[video_id] = {
                "caminho": destino,
                "baixado_em": time.time(),
                "query": query_origem,
                "fonte": self._proveniencia(video),
            }
            itens.append(
                MediaItem(
                    caminho=destino,
                    categoria=f"pexels/score={score:.1f}/fonte=api",
                    tipo="video",
                    pontuacao=score,
                    fonte=self._metadata[video_id]["fonte"],
                )
            )

        if itens:
            self._salvar_metadata()

        print(
            "📦 Resultado final do trecho: "
            f"candidatos_pontuados={len(candidatos_pontuados)} "
            f"duplicados_entre_queries={duplicados_entre_queries} "
            f"reutilizados_do_cache={reutilizados_do_cache} "
            f"baixados_agora={baixados_agora} "
            f"falhas_download={falhas_download} "
            f"bloqueados_por_teto_download={bloqueados_por_teto_download} "
            f"bloqueados_por_teto_trecho={bloqueados_por_teto_trecho} "
            f"-> itens_finais={len(itens)}"
        )

        return itens

    def validar_video(self, item: MediaItem) -> bool:
        return _validar_arquivo_video(item.caminho)
