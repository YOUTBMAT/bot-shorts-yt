import json
import os
import tempfile
import unittest
from unittest import mock

from models.media import ArquivoEstadoInvalidoError, escrever_json_atomico, ler_json_versionado
from services import media_service, youtube_service as yt


class IntegridadeEstadoTest(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, self.pasta, True)

    def _p(self, nome):
        return os.path.join(self.pasta, nome)

    def _escrever(self, nome, conteudo):
        with open(self._p(nome), "w", encoding="utf-8") as f:
            f.write(conteudo)
        return self._p(nome)

    def test_historico_formato_antigo_e_migrado(self):
        caminho = self._escrever("h.json", json.dumps(["a.mp4", "b.mp4"]))
        manager = media_service.MediaManager(provider=mock.Mock(), arquivo_historico=caminho)
        self.assertEqual(manager._historico, ["a.mp4", "b.mp4"])
        manager.confirmar_uso("c.mp4")
        with open(caminho, encoding="utf-8") as f:
            novo = json.load(f)
        self.assertEqual(novo["versao"], 1)
        self.assertEqual(novo["itens"], ["a.mp4", "b.mp4", "c.mp4"])

    def test_historico_corrompido_levanta_erro_claro(self):
        caminho = self._escrever("h.json", "{nao e json")
        with self.assertRaises(ArquivoEstadoInvalidoError) as ctx:
            media_service.MediaManager(provider=mock.Mock(), arquivo_historico=caminho)
        self.assertIn("nao sera recriado vazio", str(ctx.exception))

    def test_versao_futura_rejeitada(self):
        caminho = self._escrever("h.json", json.dumps({"versao": 99, "itens": []}))
        with self.assertRaises(ArquivoEstadoInvalidoError):
            media_service.MediaManager(provider=mock.Mock(), arquivo_historico=caminho)

    def test_metadata_antigo_sem_versao_migra_e_corrompido_falha(self):
        caminho = self._escrever("metadata.json", json.dumps({"1": {"caminho": "x.mp4", "baixado_em": 1}}))
        provider = media_service.PexelsMediaProvider.__new__(media_service.PexelsMediaProvider)
        provider.metadata_path = caminho
        self.assertIn("1", provider._carregar_metadata())
        provider._metadata = provider._carregar_metadata()
        provider._salvar_metadata()
        with open(caminho, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["versao"], 1)
        self._escrever("metadata.json", "[[")
        with self.assertRaises(ArquivoEstadoInvalidoError):
            provider._carregar_metadata()

    def test_estado_publicacao_antigo_migra_e_corrompido_falha(self):
        caminho = self._escrever("estado.json", json.dumps({"publicacoes": {"h": {"status": "PUBLICADO", "video_id": "v"}}}))
        with mock.patch.object(yt, "ESTADO_PUBLICACAO_PATH", caminho):
            estado = yt._carregar_estado_publicacao()
            self.assertEqual(estado["publicacoes"]["h"]["video_id"], "v")
            yt._salvar_estado_publicacao(estado)
            with open(caminho, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["versao"], 1)
            self._escrever("estado.json", "")
            with self.assertRaises(RuntimeError):
                yt._carregar_estado_publicacao()

    def test_temp_orfao_nao_corrompe_original(self):
        caminho = self._escrever("estado.json", json.dumps({"versao": 1, "publicacoes": {}}))
        self._escrever("estado.json.tmp", '{"versao": 1, "publicacoes": {"meio')  # escrita interrompida
        dados, versao = ler_json_versionado(caminho, "t", 1)
        self.assertEqual((dados["publicacoes"], versao), ({}, 1))
        escrever_json_atomico(caminho, {"versao": 1, "publicacoes": {"h": {}}})
        with open(caminho, encoding="utf-8") as f:
            self.assertIn("h", json.load(f)["publicacoes"])
        with open(caminho + ".bak", encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"versao": 1, "publicacoes": {}})
        self.assertFalse(os.path.exists(caminho + ".tmp"))
        self.assertFalse(os.path.exists(caminho + ".bak.tmp"))

    def test_json_corrompido_nao_sobrescreve_backup_nem_estado(self):
        caminho = self._escrever("estado.json", "{nao e json")
        with self.assertRaises(ArquivoEstadoInvalidoError):
            escrever_json_atomico(caminho, {"versao": 1, "publicacoes": {}})
        with open(caminho, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{nao e json")
        self.assertFalse(os.path.exists(caminho + ".bak"))

    def test_falha_na_troca_mantem_original(self):
        caminho = self._escrever("estado.json", json.dumps({"versao": 1, "publicacoes": {}}))
        with mock.patch("models.media.os.replace", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                escrever_json_atomico(caminho, {"versao": 1, "publicacoes": {"x": {}}})
        with open(caminho, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["publicacoes"], {})


if __name__ == "__main__":
    unittest.main()
