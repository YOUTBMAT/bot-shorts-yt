import json
import os
import tempfile
import unittest
from unittest import mock

import requests

from services import youtube_statistics


class YouTubeStatisticsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.estado = os.path.join(self.tmp.name, "estado.json")
        self.metricas = os.path.join(self.tmp.name, "metricas.json")

    def _gravar_estado(self, publicacoes):
        with open(self.estado, "w", encoding="utf-8") as arquivo:
            json.dump({"publicacoes": publicacoes}, arquivo)

    def test_nao_chama_api_sem_ids(self):
        self._gravar_estado({})
        with mock.patch.dict(os.environ, {"YOUTUBE_API_KEY": "test-key"}), \
                mock.patch.object(youtube_statistics.requests, "get") as get:
            youtube_statistics.coletar_estatisticas_publicas(self.estado, self.metricas)

        get.assert_not_called()
        self.assertFalse(os.path.exists(self.metricas))

    def test_pula_sem_chave_com_log_claro(self):
        self._gravar_estado({"hash": {"status": "PUBLICADO", "video_id": "video-1"}})
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(youtube_statistics.requests, "get") as get, \
                self.assertLogs("services.youtube_statistics", level="INFO") as logs:
            youtube_statistics.coletar_estatisticas_publicas(self.estado, self.metricas)

        get.assert_not_called()
        self.assertIn("YOUTUBE_API_KEY não configurada", logs.output[0])

    def test_lotes_unicos_registra_estatisticas_e_ids_indisponiveis(self):
        ids = [f"video-{numero}" for numero in range(51)]
        publicacoes = {
            f"hash-{numero}": {"status": "PUBLICADO", "video_id": video_id}
            for numero, video_id in enumerate(ids)
        }
        publicacoes["duplicado"] = {"status": "PRIVADO", "video_id": ids[0]}
        self._gravar_estado(publicacoes)

        def responder(_url, params, timeout):
            self.assertEqual(timeout, youtube_statistics.TIMEOUT_S)
            itens = []
            if params["id"] == ",".join(ids[:50]):
                itens = [{
                    "id": ids[0],
                    "statistics": {"viewCount": "123", "likeCount": "8", "commentCount": "2"},
                    "status": {"privacyStatus": "public"},
                }]
            resposta = mock.Mock()
            resposta.json.return_value = {"items": itens}
            return resposta

        with mock.patch.dict(os.environ, {"YOUTUBE_API_KEY": "test-key"}), \
                mock.patch.object(youtube_statistics.requests, "get", side_effect=responder) as get:
            youtube_statistics.coletar_estatisticas_publicas(self.estado, self.metricas)

        self.assertEqual(get.call_count, 2)
        for chamada in get.call_args_list:
            params = chamada.kwargs["params"]
            self.assertEqual(chamada.args[0], youtube_statistics.YOUTUBE_VIDEOS_URL)
            self.assertEqual(params["part"], "statistics,status")
            self.assertEqual(params["key"], "test-key")
            self.assertLessEqual(len(params["id"].split(",")), 50)

        with open(self.metricas, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        registros = dados["estatisticas_youtube"]
        self.assertEqual(len(registros), 51)
        disponivel = registros[0]
        self.assertEqual(
            {chave: disponivel[chave] for chave in ("video_id", "views", "likes", "comentarios", "privacyStatus")},
            {
                "video_id": ids[0],
                "views": 123,
                "likes": 8,
                "comentarios": 2,
                "privacyStatus": "public",
            },
        )
        self.assertTrue(disponivel["data"].endswith("Z"))
        indisponivel = next(registro for registro in registros if registro["video_id"] == ids[50])
        self.assertEqual(indisponivel["status"], "indisponivel")
        self.assertTrue(indisponivel["data"].endswith("Z"))

    def test_falha_http_ou_rede_nao_levanta_nem_registra_chave(self):
        self._gravar_estado({"hash": {"status": "PUBLICADO", "video_id": "video-1"}})
        chave = "test-key"
        erro_http = requests.HTTPError(f"HTTP 403 for ?key={chave}")
        erro_http.response = mock.Mock(status_code=403)
        for erro in (
            requests.ConnectionError(f"request URL ?key={chave}"),
            erro_http,
        ):
            with self.subTest(erro=type(erro).__name__), \
                    mock.patch.dict(os.environ, {"YOUTUBE_API_KEY": chave}), \
                    mock.patch.object(youtube_statistics.requests, "get", side_effect=erro), \
                    self.assertLogs("services.youtube_statistics", level="WARNING") as logs:
                youtube_statistics.coletar_estatisticas_publicas(self.estado, self.metricas)

            self.assertNotIn(chave, "\n".join(logs.output))

        self.assertFalse(os.path.exists(self.metricas))


if __name__ == "__main__":
    unittest.main()
