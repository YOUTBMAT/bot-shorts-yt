"""Modelos de dominio compartilhados pela biblioteca de midia."""

import json
import os
from dataclasses import dataclass
from typing import Optional


class FundoInvalidoError(RuntimeError):
    """Indica que um video de fundo nao pode ser usado pelo pipeline."""


@dataclass
class MediaItem:
    """Item de midia localmente disponivel para o pipeline."""

    caminho: str
    categoria: str
    tipo: str
    pontuacao: Optional[float] = None
    fonte: Optional[dict] = None  # proveniencia (url, autor, id, licenca) quando a midia e remota


class ArquivoEstadoInvalidoError(RuntimeError):
    """Arquivo de estado/historico/cache ilegivel, corrompido ou de versao desconhecida."""


def ler_json_versionado(caminho: str, nome: str, versao_atual: int):
    """Le um JSON de estado. Retorna (dados, versao); versao 0 = formato antigo sem campo "versao".

    Nunca devolve vazio em silencio: arquivo ilegivel/corrompido ou de versao
    futura levanta ArquivoEstadoInvalidoError (o chamador decide se aborta).
    Arquivo inexistente retorna (None, versao_atual)."""
    if not os.path.exists(caminho):
        return None, versao_atual
    try:
        with open(caminho, "r", encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
    except (OSError, ValueError) as err:
        raise ArquivoEstadoInvalidoError(
            f"{nome}: nao foi possivel ler '{caminho}' ({err}). Corrija ou remova o arquivo manualmente; "
            "nao sera recriado vazio para evitar repeticao de conteudo."
        ) from err
    versao = dados.get("versao", 0) if isinstance(dados, dict) else 0
    if not isinstance(versao, int) or isinstance(versao, bool) or versao < 0 or versao > versao_atual:
        raise ArquivoEstadoInvalidoError(
            f"{nome}: versao '{versao}' de '{caminho}' nao suportada (maxima {versao_atual})."
        )
    return dados, versao


def escrever_json_atomico(caminho: str, dados) -> None:
    """Grava JSON atomicamente, preservando a versão válida anterior em '.bak'."""
    temporario = caminho + ".tmp"
    backup = caminho + ".bak"
    backup_temporario = backup + ".tmp"

    if os.path.exists(caminho):
        with open(caminho, "rb") as arquivo:
            anterior = arquivo.read()
        try:
            json.loads(anterior)
        except (UnicodeDecodeError, ValueError) as err:
            raise ArquivoEstadoInvalidoError(
                f"Não foi possível preservar '{caminho}': o estado atual não contém JSON válido."
            ) from err
        try:
            with open(backup_temporario, "wb") as arquivo:
                arquivo.write(anterior)
                arquivo.flush()
                os.fsync(arquivo.fileno())
            os.replace(backup_temporario, backup)
        finally:
            if os.path.exists(backup_temporario):
                os.remove(backup_temporario)

    with open(temporario, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=2)
        arquivo.write("\n")
        arquivo.flush()
        os.fsync(arquivo.fileno())
    os.replace(temporario, caminho)
