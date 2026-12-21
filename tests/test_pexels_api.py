"""Testes: pexels_api. Ver tests/README.md."""

import io
import json
import os
import tempfile
import time
import unittest
import urllib.error
from urllib.parse import parse_qs, urlsplit
from unittest import mock

from tests._helpers import media_service  # noqa: E402

# ===========================================================================
# 1. Geração de queries visuais
# ===========================================================================
class TestQueriesVisuais(unittest.TestCase):
    def setUp(self):
        self.provider = media_service.PexelsMediaProvider.__new__(media_service.PexelsMediaProvider)

    def test_saturno_gera_queries_visuais_em_ingles(self):
        roteiro = "Saturno possui aneis formados por milhoes de particulas ha bilhoes de anos."
        queries = self.provider._gerar_queries_visuais(roteiro)
        self.assertIn("saturn rings", queries)
        self.assertTrue(any("saturn" in q or "planet" in q for q in queries))

    def test_baleia_gera_queries_visuais_em_ingles(self):
        roteiro = "Uma baleia azul pode pesar mais de cem toneladas e viver no oceano profundo."
        queries = self.provider._gerar_queries_visuais(roteiro)
        self.assertTrue(any("whale" in q for q in queries))

    def test_ignora_palavras_abstratas_e_numeros(self):
        roteiro = "Saturno tem aneis formados ha milhoes de anos, um recorde de bilhoes de toneladas."
        queries = self.provider._gerar_queries_visuais(roteiro)
        texto_unido = " ".join(queries).lower()
        for palavra_proibida in ("anos", "milhoes", "bilhoes", "recorde", "toneladas"):
            self.assertNotIn(palavra_proibida, texto_unido)

    def test_fallback_generico_quando_roteiro_sem_termo_visual(self):
        roteiro = "de para com em muito"  # só stopwords
        queries = self.provider._gerar_queries_visuais(roteiro)
        self.assertTrue(len(queries) >= 1)

    def test_nao_ultrapassa_limite_maximo_de_queries(self):
        roteiro = (
            "saturno marte lua sol terra estrela galaxia universo planeta asteroide "
            "cometa foguete astronauta satelite nasa gravidade oceano mar baleia tubarao"
        )
        queries = self.provider._gerar_queries_visuais(roteiro)
        self.assertLessEqual(len(queries), media_service.MAX_PALAVRAS_CHAVE_PESQUISA)




# ===========================================================================
# 1.1 Query semântica contextual (Fase 2.1)
# ===========================================================================
class TestQueriesVisuaisSemanticas(unittest.TestCase):
    """Cobre a auditoria de qualidade de queries pedida na Fase 2.1: um
    trecho sem entidade nomeada não pode mais produzir palavras soltas em
    português como query ('estamos', 'corpo', 'morte'...) — ver
    `CONCEITOS_CONTEXTUAIS_PT_EN` / `_gerar_queries_visuais()`."""

    def setUp(self):
        self.provider = media_service.PexelsMediaProvider.__new__(media_service.PexelsMediaProvider)

    # --- Teste 1: palavras inúteis não viram query isolada ---------------
    def test_palavras_de_discurso_nunca_viram_query(self):
        texto = "Nao estamos falando de um monstro de filme."
        queries = self.provider._gerar_queries_visuais(texto)
        texto_unido = " ".join(queries).lower()
        for palavra_proibida in ("estamos", "falando", "filme"):
            self.assertNotIn(palavra_proibida, texto_unido)

    # --- Teste 2: entidade (Cachalote) ------------------------------------
    def test_cachalote_gera_conceitos_de_baleia_e_ecolocalizacao(self):
        texto = "A Cachalote consegue emitir cliques sonoros."
        queries = self.provider._gerar_queries_visuais(texto)
        texto_unido = " ".join(queries).lower()
        self.assertIn("sperm whale", texto_unido)
        self.assertTrue("whale" in texto_unido and "echolocation" in texto_unido)

    # --- Teste 3: contexto sem entidade nomeada ---------------------------
    def test_criatura_sem_nome_usa_contexto_de_profundezas_do_mar(self):
        texto = "uma criatura real que navega pelas profundezas"
        queries = self.provider._gerar_queries_visuais(texto)
        texto_unido = " ".join(queries).lower()
        self.assertTrue(any(termo in texto_unido for termo in ("deep sea", "underwater", "marine")))
        # nenhuma das palavras cruas em português deveria sobrar como query
        for palavra_proibida in ("criatura", "real", "navega", "profundezas"):
            self.assertNotIn(palavra_proibida, texto_unido)

    # --- Teste 4: ação -----------------------------------------------------
    def test_foguete_decolando_gera_rocket_launch(self):
        texto = "um foguete decolando rumo ao espaco"
        queries = self.provider._gerar_queries_visuais(texto)
        texto_unido = " ".join(queries).lower()
        self.assertIn("rocket launch", texto_unido)

    # --- Teste 5: conceito composto (nunca palavra isolada genérica) -----
    def test_animal_marinho_perigoso_gera_conceito_composto(self):
        texto = "um animal marinho perigoso"
        queries = self.provider._gerar_queries_visuais(texto)
        for query in queries:
            self.assertGreaterEqual(len(query.split()), 2)  # sempre multipalavra
        self.assertNotIn("animal", queries)
        self.assertNotIn("perigoso", queries)

    # --- Teste 6: deduplicação --------------------------------------------
    def test_queries_duplicadas_sao_removidas(self):
        texto = "cachalote cachalote cachalote"
        queries = self.provider._gerar_queries_visuais(texto)
        self.assertEqual(len(queries), len(set(queries)))

    # --- Teste 7: limite respeitado com entidade+conceito juntos ---------
    def test_limite_maximo_respeitado_combinando_entidade_e_conceito(self):
        texto = (
            "cachalote baleia tubarao golfinho criatura perigoso profundezas "
            "predador nadando atacando"
        )
        queries = self.provider._gerar_queries_visuais(texto)
        self.assertLessEqual(len(queries), media_service.MAX_PALAVRAS_CHAVE_PESQUISA)

    # --- Teste 8: fallback quando não há candidato nenhum -----------------
    def test_texto_sem_conceito_visual_usa_fallback_generico_composto(self):
        texto = "isso porem tambem assim entao"  # só stopwords/conectivos
        queries = self.provider._gerar_queries_visuais(texto)
        self.assertTrue(len(queries) >= 1)
        for query in queries:
            self.assertIn(query, media_service.PEXELS_QUERIES_FALLBACK_GENERICAS)

    # --- Teste 9: acentuação não quebra o processamento --------------------
    def test_acentos_nao_quebram_geracao_de_queries(self):
        texto = "Cachalote no oceano, perto de um orgao vital, na agua profunda."
        queries = self.provider._gerar_queries_visuais(texto)  # não deve lançar exceção
        self.assertTrue(len(queries) >= 1)

    # --- Teste 10: números não quebram o processamento ---------------------
    def test_numeros_nao_quebram_geracao_de_queries(self):
        texto = "230 dB e mais forte que qualquer som conhecido"
        queries = self.provider._gerar_queries_visuais(texto)  # não deve lançar exceção
        self.assertIsInstance(queries, list)

    # --- Teste 11: texto vazio ----------------------------------------------
    def test_texto_vazio_usa_fallback_seguro(self):
        queries = self.provider._gerar_queries_visuais("")
        self.assertTrue(len(queries) >= 1)
        for query in queries:
            self.assertIn(query, media_service.PEXELS_QUERIES_FALLBACK_GENERICAS)

    # --- Teste 12: texto muito curto ----------------------------------------
    def test_texto_muito_curto_usa_fallback_seguro(self):
        queries = self.provider._gerar_queries_visuais("e")
        self.assertTrue(len(queries) >= 1)

    # --- Extras: prioridade e composição ------------------------------------
    def test_entidade_tem_prioridade_sobre_conceito_generico(self):
        # "cachalote" (entidade) e "profundezas" (conceito) no mesmo
        # trecho: a entidade, mais específica, deve aparecer nas queries.
        texto = "o cachalote vive nas profundezas do oceano"
        queries = self.provider._gerar_queries_visuais(texto)
        texto_unido = " ".join(queries).lower()
        self.assertIn("sperm whale", texto_unido)

    def test_fallback_generico_nunca_contem_palavra_solta_em_portugues(self):
        for query in media_service.PEXELS_QUERIES_FALLBACK_GENERICAS:
            self.assertGreaterEqual(len(query.split()), 2)




# ===========================================================================
# 2. Tratamento de status HTTP / timeout / JSON inválido no Pexels
# ===========================================================================
class TestPexelsBusca(unittest.TestCase):
    def setUp(self):
        self.provider = media_service.PexelsMediaProvider.__new__(media_service.PexelsMediaProvider)
        self.provider.api_key = "chave-de-teste-1234567890"

    def _mock_urlopen_sucesso(self, corpo: dict):
        resposta = mock.MagicMock()
        resposta.read.return_value = json.dumps(corpo).encode("utf-8")
        resposta.__enter__.return_value = resposta
        resposta.__exit__.return_value = False
        return mock.patch("services.media.pexels_api.urllib.request.urlopen", return_value=resposta)

    def test_200_retorna_lista_de_videos(self):
        with self._mock_urlopen_sucesso({"videos": [{"id": 1}, {"id": 2}]}):
            resultado = self.provider._buscar("saturn rings")
        self.assertEqual(len(resultado), 2)

    def test_busca_envia_orientation_portrait(self):
        capturado = {}

        def fake_urlopen(requisicao, timeout=None):
            capturado["params"] = parse_qs(urlsplit(requisicao.full_url).query)
            resposta = mock.MagicMock()
            resposta.read.return_value = b'{"videos":[]}'
            resposta.__enter__.return_value = resposta
            return resposta

        with mock.patch(
            "services.media.pexels_api.urllib.request.urlopen", side_effect=fake_urlopen
        ):
            self.provider._buscar("saturn rings")

        self.assertEqual(capturado["params"]["orientation"], ["portrait"])

    def _mock_http_error(self, codigo: int, corpo: bytes = b'{"error":"x"}'):
        erro = urllib.error.HTTPError(
            url="https://api.pexels.com/v1/videos/search",
            code=codigo,
            msg="erro",
            hdrs=None,
            fp=io.BytesIO(corpo),
        )
        return mock.patch("services.media.pexels_api.urllib.request.urlopen", side_effect=erro)

    def test_401_mensagem_especifica_de_credencial(self):
        with self._mock_http_error(401):
            with self.assertRaises(RuntimeError) as ctx:
                self.provider._buscar("saturn rings")
        self.assertIn("401", str(ctx.exception))
        self.assertIn("PEXELS_API_KEY", str(ctx.exception))

    def test_403_mensagem_especifica_de_acesso_negado(self):
        with self._mock_http_error(403):
            with self.assertRaises(RuntimeError) as ctx:
                self.provider._buscar("saturn rings")
        self.assertIn("403", str(ctx.exception))

    def test_429_mensagem_especifica_de_limite(self):
        with self._mock_http_error(429):
            with self.assertRaises(RuntimeError) as ctx:
                self.provider._buscar("saturn rings")
        self.assertIn("429", str(ctx.exception))

    def test_500_mensagem_especifica_de_servidor(self):
        with self._mock_http_error(500):
            with self.assertRaises(RuntimeError) as ctx:
                self.provider._buscar("saturn rings")
        self.assertIn("500", str(ctx.exception))

    def test_503_mensagem_especifica_de_servidor(self):
        with self._mock_http_error(503):
            with self.assertRaises(RuntimeError) as ctx:
                self.provider._buscar("saturn rings")
        self.assertIn("503", str(ctx.exception))

    def test_timeout_vira_runtimeerror(self):
        with mock.patch("services.media.pexels_api.urllib.request.urlopen", side_effect=TimeoutError("timed out")):
            with self.assertRaises(RuntimeError) as ctx:
                self.provider._buscar("saturn rings")
        self.assertIn("timeout", str(ctx.exception).lower())

    def test_json_invalido_vira_runtimeerror(self):
        resposta = mock.MagicMock()
        resposta.read.return_value = b"isto nao e json"
        resposta.__enter__.return_value = resposta
        resposta.__exit__.return_value = False
        with mock.patch("services.media.pexels_api.urllib.request.urlopen", return_value=resposta):
            with self.assertRaises(RuntimeError) as ctx:
                self.provider._buscar("saturn rings")
        self.assertIn("JSON", str(ctx.exception))

    def test_erro_nunca_expoe_a_api_key_no_log(self):
        with mock.patch("builtins.print") as mock_print:
            with self._mock_http_error(403, corpo=b"chave-de-teste-1234567890 invalida"):
                with self.assertRaises(RuntimeError):
                    self.provider._buscar("saturn rings")
        for chamada in mock_print.call_args_list:
            texto_logado = " ".join(str(a) for a in chamada.args)
            self.assertNotIn("chave-de-teste-1234567890", texto_logado)




# ===========================================================================
# 15. User-Agent do Pexels + diagnóstico específico do bloqueio Cloudflare
#     (HTTP 403 / "error code: 1010") — Problema 1 da auditoria
# ===========================================================================
class TestPexelsUserAgentECloudflare(unittest.TestCase):
    def setUp(self):
        self.provider = media_service.PexelsMediaProvider.__new__(media_service.PexelsMediaProvider)
        self.provider.api_key = "chave-de-teste-1234567890"

    def test_busca_envia_user_agent_de_navegador(self):
        capturado = {}

        class _RespostaFake:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps({"videos": []}).encode("utf-8")

        def fake_urlopen(requisicao, timeout=None):
            capturado["headers"] = dict(requisicao.header_items())
            return _RespostaFake()

        with mock.patch("services.media.pexels_api.urllib.request.urlopen", side_effect=fake_urlopen):
            self.provider._buscar("saturn rings")

        # urllib normaliza o nome do header para "User-agent" (capitalização
        # própria dele) — o que importa é que o valor de navegador chegou.
        headers_lower = {k.lower(): v for k, v in capturado["headers"].items()}
        self.assertIn("user-agent", headers_lower)
        self.assertEqual(headers_lower["user-agent"], media_service.PEXELS_USER_AGENT)
        self.assertNotIn("python-urllib", headers_lower["user-agent"].lower())

    def test_download_envia_user_agent_de_navegador(self):
        capturado = {}

        class _RespostaFake:
            def __init__(self):
                self.lido = False

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, _tamanho=-1):
                if self.lido:
                    return b""
                self.lido = True
                return b"conteudo-fake-de-video"

        def fake_urlopen(requisicao, timeout=None):
            capturado["headers"] = dict(requisicao.header_items())
            return _RespostaFake()

        destino = os.path.join(_diretorio_temporario_para_teste(self), "video.mp4")
        with mock.patch("services.media.pexels_api.urllib.request.urlopen", side_effect=fake_urlopen):
            ok = self.provider._baixar_arquivo("https://player.vimeo.com/x.mp4", destino)

        self.assertTrue(ok)
        headers_lower = {k.lower(): v for k, v in capturado["headers"].items()}
        self.assertIn("user-agent", headers_lower)
        self.assertEqual(headers_lower["user-agent"], media_service.PEXELS_USER_AGENT)

    def test_403_com_corpo_1010_gera_mensagem_especifica_de_cloudflare(self):
        corpo = b"error code: 1010"

        class _ErroFake(urllib.error.HTTPError):
            def __init__(self):
                super().__init__("https://api.pexels.com/v1/videos/search", 403, "Forbidden", {}, io.BytesIO(corpo))

            def read(self):
                return corpo

        with mock.patch("services.media.pexels_api.urllib.request.urlopen", side_effect=_ErroFake()):
            with self.assertRaises(RuntimeError) as ctx:
                self.provider._buscar("saturn rings")

        self.assertIn("Cloudflare", str(ctx.exception))
        self.assertIn("1010", str(ctx.exception))
        # E continua sem nunca vazar a API key na mensagem.
        self.assertNotIn(self.provider.api_key, str(ctx.exception))

    def test_403_sem_1010_mantem_mensagem_generica_de_conta_key(self):
        corpo = b'{"error":"forbidden"}'

        class _ErroFake(urllib.error.HTTPError):
            def __init__(self):
                super().__init__("https://api.pexels.com/v1/videos/search", 403, "Forbidden", {}, io.BytesIO(corpo))

            def read(self):
                return corpo

        with mock.patch("services.media.pexels_api.urllib.request.urlopen", side_effect=_ErroFake()):
            with self.assertRaises(RuntimeError) as ctx:
                self.provider._buscar("saturn rings")

        self.assertNotIn("Cloudflare", str(ctx.exception))
        self.assertIn("pexels.com/api", str(ctx.exception))




def _diretorio_temporario_para_teste(testcase: unittest.TestCase) -> str:
    import tempfile

    diretorio = tempfile.mkdtemp()
    testcase.addCleanup(lambda: __import__("shutil").rmtree(diretorio, ignore_errors=True))
    return diretorio




# ===========================================================================
# 19. PexelsMediaProvider._buscar_com_fallback_de_queries() — cascata,
#     cache de execução e teto de downloads (Fase 2, itens 6/7/19)
# ===========================================================================
class TestBuscarComFallbackDeQueries(unittest.TestCase):
    def setUp(self):
        self.provider = media_service.PexelsMediaProvider.__new__(media_service.PexelsMediaProvider)
        self.provider.api_key = "chave-de-teste"
        self.provider.cache_dir = "/tmp/cache_teste_fase2"
        self.provider.metadata_path = "/tmp/cache_teste_fase2/metadata.json"
        self.provider._metadata = {}
        self.provider._rejeitados_nesta_execucao = set()
        self.provider._cache_busca_execucao = {}
        self.provider._downloads_nesta_execucao = 0
        self.provider.fallback_landscape_searches = 0

    def _video(self, video_id, duration=12, width=1920, height=1080):
        return {
            "id": video_id,
            "duration": duration,
            "width": width,
            "height": height,
            "video_files": [{"width": width, "height": height, "fps": 30, "link": f"https://cdn/{video_id}.mp4"}],
        }

    def test_cascata_pula_para_proxima_query_quando_a_primeira_nao_acha_nada(self):
        chamadas = []

        def fake_buscar(query, orientation):
            chamadas.append((query, orientation))
            if query == "saturn rings":
                return []  # 1ª query sem resultados
            return [self._video(1)]  # 2ª query funciona

        with mock.patch.object(self.provider, "_buscar", side_effect=fake_buscar), mock.patch.object(
            self.provider, "_baixar_arquivo", return_value=True
        ), mock.patch.object(self.provider, "_salvar_metadata"):
            itens = self.provider._buscar_com_fallback_de_queries(
                ["saturn rings", "saturn planet"], duracao_alvo=6.0, ids_evitar=set()
            )

        self.assertEqual(
            chamadas,
            [
                ("saturn rings", "portrait"),
                ("saturn rings", "landscape"),
                ("saturn planet", "portrait"),
                ("saturn planet", "landscape"),
            ],
        )
        self.assertEqual(len(itens), 1)

    def test_mesma_query_repetida_entre_chamadas_nao_dispara_2a_requisicao(self):
        chamadas = []

        def fake_buscar(query, orientation):
            chamadas.append((query, orientation))
            return [self._video(1)]

        with mock.patch.object(self.provider, "_buscar", side_effect=fake_buscar), mock.patch.object(
            self.provider, "_baixar_arquivo", return_value=True
        ), mock.patch.object(self.provider, "_salvar_metadata"):
            self.provider._buscar_com_fallback_de_queries(["saturn rings"], duracao_alvo=6.0, ids_evitar=set())
            # 2ª "cena" gera a MESMA query — não deve chamar a API de novo.
            self.provider._buscar_com_fallback_de_queries(["saturn rings"], duracao_alvo=6.0, ids_evitar=set())

        self.assertEqual(
            chamadas, [("saturn rings", "portrait"), ("saturn rings", "landscape")]
        )

    def test_nao_consulta_landscape_quando_portrait_ja_tem_tres_candidatos(self):
        chamadas = []

        def fake_buscar(query, orientation):
            chamadas.append((query, orientation))
            return [self._video(video_id) for video_id in (1, 2, 3)]

        with mock.patch.object(self.provider, "_buscar", side_effect=fake_buscar), mock.patch.object(
            self.provider, "_baixar_arquivo", return_value=True
        ), mock.patch.object(self.provider, "_salvar_metadata"):
            self.provider._buscar_com_fallback_de_queries(["q1"], 6.0, set())

        self.assertEqual(chamadas, [("q1", "portrait")])
        self.assertEqual(self.provider.fallback_landscape_searches, 0)

    def test_fallback_landscape_une_e_deduplica_preservando_portrait(self):
        chamadas = []

        def fake_buscar(query, orientation):
            chamadas.append((query, orientation))
            if orientation == "portrait":
                return [self._video(1), self._video(2)]
            return [self._video(1), self._video(3)]

        with mock.patch.object(self.provider, "_buscar", side_effect=fake_buscar), mock.patch.object(
            self.provider, "_baixar_arquivo", return_value=True
        ), mock.patch.object(self.provider, "_salvar_metadata"), mock.patch(
            "builtins.print"
        ) as mock_print:
            itens = self.provider._buscar_com_fallback_de_queries(["q1"], 6.0, set())

        self.assertEqual(chamadas, [("q1", "portrait"), ("q1", "landscape")])
        self.assertEqual(self.provider.fallback_landscape_searches, 1)
        self.assertEqual(len(itens), 2)
        self.assertEqual([os.path.basename(item.caminho) for item in itens], ["1.mp4", "2.mp4"])
        saida = "\n".join(" ".join(map(str, call.args)) for call in mock_print.call_args_list)
        self.assertIn("candidatos_examinados=3", saida)

    def test_cache_de_busca_separa_orientacoes(self):
        with mock.patch.object(self.provider, "_buscar", return_value=[]) as buscar:
            self.provider._buscar_cacheado("q1", "portrait")
            self.provider._buscar_cacheado("q1", "portrait")
            self.provider._buscar_cacheado("q1", "landscape")
            self.provider._buscar_cacheado("q1", "landscape")

        self.assertEqual(
            buscar.call_args_list,
            [mock.call("q1", "portrait"), mock.call("q1", "landscape")],
        )
        self.assertEqual(
            set(self.provider._cache_busca_execucao),
            {("q1", "portrait"), ("q1", "landscape")},
        )

    def test_para_de_buscar_queries_apos_achar_candidatos_suficientes(self):
        chamadas = []

        def fake_buscar(query, orientation):
            chamadas.append((query, orientation))
            # cada query já devolve BROLL_CANDIDATOS_POR_TRECHO_ALVO vídeos distintos
            return [self._video(v) for v in range(100, 100 + media_service.BROLL_CANDIDATOS_POR_TRECHO_ALVO)]

        with mock.patch.object(self.provider, "_buscar", side_effect=fake_buscar), mock.patch.object(
            self.provider, "_baixar_arquivo", return_value=True
        ), mock.patch.object(self.provider, "_salvar_metadata"):
            self.provider._buscar_com_fallback_de_queries(
                ["q1", "q2", "q3", "q4"], duracao_alvo=6.0, ids_evitar=set()
            )

        # a 1ª query já rendeu candidatos suficientes — não deveria ter
        # gastado busca nenhuma das outras 3.
        self.assertEqual(chamadas, [("q1", "portrait")])

    def test_respeita_teto_de_downloads_da_execucao(self):
        self.provider._downloads_nesta_execucao = media_service.PEXELS_MAX_DOWNLOADS  # já no teto

        with mock.patch.object(self.provider, "_buscar", return_value=[self._video(1)]), mock.patch.object(
            self.provider, "_baixar_arquivo", return_value=True
        ) as mock_baixar:
            itens = self.provider._buscar_com_fallback_de_queries(["q1"], duracao_alvo=6.0, ids_evitar=set())

        mock_baixar.assert_not_called()
        self.assertEqual(itens, [])

    def test_limita_downloads_novos_a_dois_por_trecho(self):
        videos = [self._video(video_id) for video_id in range(1, 6)]
        with mock.patch.object(self.provider, "_buscar", return_value=videos), mock.patch.object(
            self.provider, "_baixar_arquivo", return_value=True
        ) as mock_baixar, mock.patch.object(self.provider, "_salvar_metadata"):
            itens = self.provider._buscar_com_fallback_de_queries(
                ["q1"], duracao_alvo=6.0, ids_evitar=set()
            )

        self.assertEqual(mock_baixar.call_count, media_service.PEXELS_MAX_DOWNLOADS_POR_TRECHO)
        self.assertEqual(len(itens), media_service.PEXELS_MAX_DOWNLOADS_POR_TRECHO)

    def test_resultados_voltam_ordenados_por_score_decrescente(self):
        def fake_buscar(query, orientation):
            return [
                self._video(1, width=1280),  # qualidade pior
                self._video(2, width=1920),  # qualidade melhor -> deve vir primeiro
            ]

        with mock.patch.object(self.provider, "_buscar", side_effect=fake_buscar), mock.patch.object(
            self.provider, "_baixar_arquivo", return_value=True
        ), mock.patch.object(self.provider, "_salvar_metadata"):
            itens = self.provider._buscar_com_fallback_de_queries(["q1"], duracao_alvo=6.0, ids_evitar=set())

        self.assertEqual(len(itens), 2)
        self.assertIn("2.mp4", itens[0].caminho)




# ===========================================================================
# 21. _escolher_ponto_de_corte_temporal() já coberto na seção 8b acima.
# 22. Rejeição de vídeo ruim (duração/resolução/preto) — cobertura já
#     existente na Fase 1 via `_validar_arquivo_video()`
#     (TestGeometriaVertical/TestPrepararClipDeFundo) e
#     `_verificar_fundo_saudavel()` — sem mudança de comportamento nesta
#     fase, então sem testes novos aqui.
# ===========================================================================


# ===========================================================================
# 23. Fase 2.1.1 — Diagnóstico do pipeline Pexels (auditoria).
#
# Cobre os 7 cenários pedidos no diagnóstico:
#   1. API retorna 0 vídeos.
#   2. API retorna vídeos, todos eliminados por filtros REAIS do código
#      (duração / já descartado nesta execução / sem arquivo utilizável).
#   3. API retorna candidato válido, que é baixado com sucesso.
#   4. API retorna candidato válido, mas o download falha.
#   5. Cache já tem o vídeo — não deve baixar de novo.
#   6. HTTP 403 / Cloudflare 1010 — diagnóstico específico já existente
#      continua funcionando.
#   7. HTTP 429 — tratamento existente continua funcionando.
#
# Mais alguns testes de sanidade sobre o próprio mecanismo de diagnóstico
# (tabela de scores, componentes batendo com o score final, e a chave da
# API nunca vazando através do novo log da cascata).
# ===========================================================================
class TestDiagnosticoFase2_1_1(unittest.TestCase):
    def setUp(self):
        self.provider = media_service.PexelsMediaProvider.__new__(media_service.PexelsMediaProvider)
        self.provider.api_key = "chave-de-teste"
        self.provider.cache_dir = "/tmp/cache_teste_fase2_1_1"
        self.provider.metadata_path = "/tmp/cache_teste_fase2_1_1/metadata.json"
        self.provider._metadata = {}
        self.provider._rejeitados_nesta_execucao = set()
        self.provider._cache_busca_execucao = {}
        self.provider._downloads_nesta_execucao = 0

    def _video(self, video_id, duration=12, width=1920, height=1080):
        return {
            "id": video_id,
            "duration": duration,
            "width": width,
            "height": height,
            "video_files": [
                {"width": width, "height": height, "fps": 30, "link": f"https://cdn/{video_id}.mp4"}
            ],
        }

    def _saida_prints(self, mock_print) -> str:
        return "\n".join(" ".join(str(a) for a in chamada.args) for chamada in mock_print.call_args_list)

    # --- Cenário 1: API retorna 0 vídeos ----------------------------------
    def test_cenario1_api_retorna_zero_videos(self):
        resposta = mock.MagicMock()
        resposta.read.return_value = json.dumps({"videos": []}).encode("utf-8")
        resposta.__enter__.return_value = resposta
        resposta.__exit__.return_value = False

        with mock.patch("services.media.pexels_api.urllib.request.urlopen", return_value=resposta), mock.patch(
            "builtins.print"
        ) as mock_print:
            itens = self.provider._buscar_com_fallback_de_queries(
                ["saturn rings"], duracao_alvo=6.0, ids_evitar=set()
            )

        saida = self._saida_prints(mock_print)
        self.assertEqual(itens, [])
        self.assertIn("resultados_recebidos=0", saida)
        self.assertIn("candidatos_examinados=0", saida)

    # --- Cenário 2: API retorna vídeos, todos eliminados por filtros -----
    def test_cenario2_api_retorna_videos_mas_todos_sao_filtrados(self):
        self.provider._rejeitados_nesta_execucao = {"20"}
        videos = [
            self._video(10, duration=2.0),  # < MEDIA_VIDEO_DURACAO_MINIMA
            dict(
                self._video(30),
                video_files=[{"width": 320, "height": 180, "fps": 30, "link": "https://cdn/30.mp4"}],
            ),  # nenhum arquivo com largura >= MIN_WIDTH
            self._video(20),  # já descartado nesta execução
        ]

        with mock.patch.object(self.provider, "_buscar", return_value=videos), mock.patch(
            "builtins.print"
        ) as mock_print:
            itens = self.provider._buscar_com_fallback_de_queries(["q1"], duracao_alvo=6.0, ids_evitar=set())

        saida = self._saida_prints(mock_print)
        self.assertEqual(itens, [])
        self.assertIn("candidatos_examinados=3", saida)
        self.assertIn("rejeitados_por_duracao=1", saida)
        self.assertIn("rejeitados_por_ausencia_de_arquivo_utilizavel=1", saida)
        self.assertIn("rejeitados_por_ja_descartado_nesta_execucao=1", saida)
        self.assertIn("candidatos_validos=0", saida)

    # --- Cenário 3: candidato válido e download funciona -------------------
    def test_cenario3_api_retorna_candidato_valido_e_baixa(self):
        with mock.patch.object(self.provider, "_buscar", return_value=[self._video(1)]), mock.patch.object(
            self.provider, "_baixar_arquivo", return_value=True
        ), mock.patch.object(self.provider, "_salvar_metadata"), mock.patch("builtins.print") as mock_print:
            itens = self.provider._buscar_com_fallback_de_queries(["q1"], duracao_alvo=6.0, ids_evitar=set())

        self.assertEqual(len(itens), 1)
        self.assertIn("fonte=api", itens[0].categoria)
        saida = self._saida_prints(mock_print)
        self.assertIn("✅ Download OK", saida)
        self.assertIn("baixados_agora=1", saida)

    # --- Cenário 4: candidato válido, mas download falha --------------------
    def test_cenario4_candidato_valido_mas_download_falha(self):
        with mock.patch.object(self.provider, "_buscar", return_value=[self._video(1)]), mock.patch.object(
            self.provider, "_baixar_arquivo", return_value=False
        ), mock.patch("builtins.print") as mock_print:
            itens = self.provider._buscar_com_fallback_de_queries(["q1"], duracao_alvo=6.0, ids_evitar=set())

        self.assertEqual(itens, [])
        saida = self._saida_prints(mock_print)
        self.assertIn("❌ Download falhou", saida)
        self.assertIn("falhas_download=1", saida)

    # --- Cenário 5: cache já tem o vídeo -> não baixa de novo --------------
    def test_cenario5_cache_contem_video_existente_nao_baixa_de_novo(self):
        self.provider._metadata = {
            "1": {"caminho": "/tmp/cache_teste_fase2_1_1/1.mp4", "baixado_em": time.time(), "query": "q1"}
        }
        with mock.patch.object(self.provider, "_cache_valido", return_value=True), mock.patch.object(
            self.provider, "_buscar", return_value=[self._video(1)]
        ), mock.patch.object(self.provider, "_baixar_arquivo") as mock_baixar, mock.patch.object(
            self.provider, "_salvar_metadata"
        ), mock.patch(
            "builtins.print"
        ) as mock_print:
            itens = self.provider._buscar_com_fallback_de_queries(["q1"], duracao_alvo=6.0, ids_evitar=set())

        mock_baixar.assert_not_called()
        self.assertEqual(len(itens), 1)
        self.assertIn("fonte=cache", itens[0].categoria)
        saida = self._saida_prints(mock_print)
        self.assertIn("Cache HIT — vídeo já baixado", saida)
        self.assertIn("reutilizados_do_cache=1", saida)

    # --- Cenário 6: HTTP 403 / Cloudflare 1010 ------------------------------
    def test_cenario6_http_403_1010_diagnostico_especifico_continua(self):
        erro = urllib.error.HTTPError(
            url="https://api.pexels.com/v1/videos/search",
            code=403,
            msg="erro",
            hdrs=None,
            fp=io.BytesIO(b"error code: 1010"),
        )
        with mock.patch("services.media.pexels_api.urllib.request.urlopen", side_effect=erro), mock.patch(
            "builtins.print"
        ) as mock_print:
            itens = self.provider._buscar_com_fallback_de_queries(["q1"], duracao_alvo=6.0, ids_evitar=set())

        self.assertEqual(itens, [])
        saida = self._saida_prints(mock_print)
        self.assertIn("Cloudflare", saida)

    # --- Cenário 7: HTTP 429 -------------------------------------------------
    def test_cenario7_http_429_diagnostico_especifico_continua(self):
        erro = urllib.error.HTTPError(
            url="https://api.pexels.com/v1/videos/search",
            code=429,
            msg="erro",
            hdrs=None,
            fp=io.BytesIO(b"{}"),
        )
        with mock.patch("services.media.pexels_api.urllib.request.urlopen", side_effect=erro), mock.patch(
            "builtins.print"
        ) as mock_print:
            itens = self.provider._buscar_com_fallback_de_queries(["q1"], duracao_alvo=6.0, ids_evitar=set())

        self.assertEqual(itens, [])
        saida = self._saida_prints(mock_print)
        self.assertIn("limite de requisições excedido", saida)

    # --- Sanidade: tabela de scores aparece quando há candidatos -----------
    def test_tabela_de_scores_aparece_quando_ha_candidatos(self):
        with mock.patch.object(
            self.provider, "_buscar", return_value=[self._video(1), self._video(2)]
        ), mock.patch.object(self.provider, "_baixar_arquivo", return_value=True), mock.patch.object(
            self.provider, "_salvar_metadata"
        ), mock.patch(
            "builtins.print"
        ) as mock_print:
            self.provider._buscar_com_fallback_de_queries(["q1"], duracao_alvo=6.0, ids_evitar=set())

        saida = self._saida_prints(mock_print)
        self.assertIn("📊 Candidatos Pexels", saida)
        self.assertIn("relevância=", saida)
        self.assertIn("qualidade=", saida)

    # --- Sanidade: componentes do score somam para o score final -----------
    def test_componentes_do_score_somam_para_o_score_final(self):
        video = self._video(1)
        arquivo = video["video_files"][0]
        score = media_service._pontuar_candidato_broll(video, arquivo, 0, 4, 6.0, set())
        c = media_service._componentes_score_candidato_broll(video, arquivo, 0, 4, 6.0, set())
        esperado = round(
            (
                media_service.BROLL_PESO_RELEVANCIA * c["relevancia"]
                + media_service.BROLL_PESO_QUALIDADE * c["qualidade"]
                + media_service.BROLL_PESO_ORIENTACAO * c["orientacao"]
                + media_service.BROLL_PESO_DURACAO * c["duracao"]
                + media_service.BROLL_PESO_DIVERSIDADE * c["diversidade"]
            )
            * 100,
            2,
        )
        self.assertEqual(score, esperado)

    # --- Sanidade: a API key nunca aparece no log da cascata ----------------
    def test_chave_nunca_aparece_no_log_da_cascata(self):
        erro = urllib.error.HTTPError(
            url="https://api.pexels.com/v1/videos/search",
            code=403,
            msg="erro",
            hdrs=None,
            fp=io.BytesIO(b"chave-de-teste invalida"),
        )
        with mock.patch("services.media.pexels_api.urllib.request.urlopen", side_effect=erro), mock.patch(
            "builtins.print"
        ) as mock_print:
            self.provider._buscar_com_fallback_de_queries(["q1"], duracao_alvo=6.0, ids_evitar=set())

        saida = self._saida_prints(mock_print)
        self.assertNotIn("chave-de-teste", saida)


if __name__ == "__main__":
    unittest.main()
