"""Autenticação e publicação de vídeos no YouTube."""

import hashlib
import json
import logging
import os
import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

from models.media import ArquivoEstadoInvalidoError, escrever_json_atomico, ler_json_versionado

YOUTUBE_CATEGORY_ID: str = "27"
YOUTUBE_TAGS = ["shorts", "curiosidades", "fatos interessantes", "ciencia", "viral"]
YOUTUBE_DESCRICAO_TEMPLATE: str = (
    "{roteiro}\n\n"
    "💡 Gostou dessa curiosidade? Inscreva-se no canal para acompanhar mais vídeos diários!\n\n"
    "#shorts #curiosidades #fatos #ciencia #conhecimento"
)
YOUTUBE_DESCRICAO_MAX: int = 5000
PEXELS_CREDITO_LINK: str = "Vídeos fornecidos por Pexels: https://www.pexels.com"
ESTADO_PUBLICACAO_PATH = "estado_publicacao.json"
MODO_PUBLICACAO_ENV = "SHORTS_PUBLICATION_MODE"
HORARIO_PUBLICACAO_ENV = "SHORTS_PUBLISH_TIME"
ANTECEDENCIA_PUBLICACAO_ENV = "SHORTS_PUBLISH_MIN_LEAD_HOURS"
MODOS_PUBLICACAO = ("public", "private", "scheduled")
LOG = logging.getLogger(__name__)
try:
    FUSO_PUBLICACAO = ZoneInfo("America/Sao_Paulo")
except ZoneInfoNotFoundError:
    if os.name != "nt":
        raise
    FUSO_PUBLICACAO = timezone(timedelta(hours=-3), "America/Sao_Paulo")
    LOG.warning(
        "Banco IANA de fusos não encontrado no Windows; usando UTC-03:00 para America/Sao_Paulo."
    )


ESTADO_PUBLICACAO_VERSAO: int = 1  # 0 = formato antigo sem "versao" (migrado ao salvar)

_REDACTAR_QUERY_KEY = re.compile(r"([?&]key=)[^&#\s'\"]+", re.IGNORECASE)
_REDACTAR_AUTHORIZATION = re.compile(
    r"(\bauthorization\b\s*[:=]\s*['\"]?)[^,\r\n'\"]+", re.IGNORECASE
)


@dataclass(frozen=True)
class ResultadoPublicacao:
    video_id: str
    status: str
    publish_at: Optional[str] = None
    reutilizada: bool = False
    colisao_agendamento: bool = False


def obter_modo_publicacao(modo: Optional[str] = None) -> str:
    valor = (modo or os.environ.get(MODO_PUBLICACAO_ENV, "scheduled")).strip().lower()
    if valor not in MODOS_PUBLICACAO:
        raise ValueError(
            f"{MODO_PUBLICACAO_ENV} deve ser public, private ou scheduled (recebido: {valor!r})."
        )
    return valor


def _normalizar_publish_at(valor: str) -> str:
    try:
        instante = datetime.fromisoformat(valor.replace("Z", "+00:00"))
    except (AttributeError, ValueError) as err:
        raise ValueError("publish_at precisa ser uma data/hora ISO 8601 válida.") from err
    if instante.tzinfo is None:
        raise ValueError("publish_at precisa incluir fuso horário.")
    return instante.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def calcular_publish_at(agora: Optional[datetime] = None) -> str:
    """Calcula a próxima ocorrência do horário local com a antecedência mínima configurada."""
    bruto_horario = os.environ.get(HORARIO_PUBLICACAO_ENV, "18:00").strip()
    try:
        horario = time.fromisoformat(bruto_horario)
    except ValueError as err:
        raise ValueError(f"{HORARIO_PUBLICACAO_ENV} deve estar no formato HH:MM.") from err
    if horario.tzinfo is not None or horario.second or horario.microsecond:
        raise ValueError(f"{HORARIO_PUBLICACAO_ENV} deve estar no formato HH:MM.")

    bruto_antecedencia = os.environ.get(ANTECEDENCIA_PUBLICACAO_ENV, "24").strip()
    try:
        horas_minimas = int(bruto_antecedencia)
    except ValueError as err:
        raise ValueError(f"{ANTECEDENCIA_PUBLICACAO_ENV} deve ser um inteiro positivo.") from err
    if horas_minimas < 1:
        raise ValueError(f"{ANTECEDENCIA_PUBLICACAO_ENV} deve ser de pelo menos 1 hora.")

    instante = agora or datetime.now(timezone.utc)
    if instante.tzinfo is None:
        raise ValueError("O instante atual precisa incluir fuso horário.")
    instante_utc = instante.astimezone(timezone.utc)
    limite = instante_utc + timedelta(hours=horas_minimas)
    data_local = instante_utc.astimezone(FUSO_PUBLICACAO).date()

    for deslocamento in range(370):
        data_candidata = data_local + timedelta(days=deslocamento)
        local = datetime.combine(data_candidata, horario, tzinfo=FUSO_PUBLICACAO)
        local_reconvertido = local.astimezone(timezone.utc).astimezone(FUSO_PUBLICACAO)
        if local_reconvertido.replace(tzinfo=None) != local.replace(tzinfo=None):
            continue
        utc = local.astimezone(timezone.utc)
        if utc >= limite:
            return utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    raise RuntimeError("Não foi possível calcular publishAt dentro do próximo ano.")


def criar_plano_publicacao(
    titulo: str,
    roteiro: str,
    midias: Optional[list] = None,
    modo: Optional[str] = None,
    publish_at: Optional[str] = None,
) -> dict:
    """Prepara e valida o corpo de videos.insert sem fazer chamadas de rede."""
    modo = obter_modo_publicacao(modo)
    if modo == "scheduled":
        publish_at = publish_at or calcular_publish_at()
        publish_at = _normalizar_publish_at(publish_at)
    elif publish_at is not None:
        raise ValueError("publish_at só pode ser informado no modo scheduled.")

    descricao = montar_descricao(roteiro, midias)
    _validar_metadados(titulo, descricao, YOUTUBE_TAGS)
    status = {
        "privacyStatus": "public" if modo == "public" else "private",
        "selfDeclaredMadeForKids": False,
    }
    if modo == "scheduled":
        status["publishAt"] = publish_at
    return {
        "modo": modo,
        "publish_at": publish_at,
        "body": {
            "snippet": {
                "title": titulo,
                "description": descricao,
                "tags": YOUTUBE_TAGS,
                "categoryId": YOUTUBE_CATEGORY_ID,
            },
            "status": status,
        },
    }


def _carregar_estado_publicacao() -> dict:
    try:
        estado, _versao = ler_json_versionado(
            ESTADO_PUBLICACAO_PATH, "❌ Upload", ESTADO_PUBLICACAO_VERSAO
        )
    except ArquivoEstadoInvalidoError as err:
        raise RuntimeError(f"❌ Upload: não foi possível ler {ESTADO_PUBLICACAO_PATH} ({err}).") from err
    if estado is None:
        return {"versao": ESTADO_PUBLICACAO_VERSAO, "publicacoes": {}}

    if not isinstance(estado, dict) or not isinstance(estado.get("publicacoes"), dict):
        raise RuntimeError(f"❌ Upload: formato inválido em {ESTADO_PUBLICACAO_PATH}.")
    return estado


def _salvar_estado_publicacao(estado: dict) -> None:
    estado["versao"] = ESTADO_PUBLICACAO_VERSAO
    try:
        escrever_json_atomico(ESTADO_PUBLICACAO_PATH, estado)
    except OSError as err:
        raise RuntimeError(
            f"❌ Upload concluído, mas não foi possível salvar {ESTADO_PUBLICACAO_PATH} ({err})."
        ) from err


_DICAS_HTTP = {
    401: "credenciais inválidas ou expiradas; gere um novo YOUTUBE_TOKEN_JSON",
    403: "permissão negada ou cota diária da API excedida; verifique o Google Cloud Console",
    400: "requisição rejeitada pela API; verifique título, descrição e o arquivo de vídeo",
    429: "limite de requisições excedido; tente novamente mais tarde",
}


def _redigir(texto: str, segredos: dict) -> str:
    """Redige segredos conhecidos, chaves em URLs e valores Authorization."""
    texto = _REDACTAR_QUERY_KEY.sub(r"\1***", texto)
    texto = _REDACTAR_AUTHORIZATION.sub(r"\1***", texto)
    for chave in ("token", "refresh_token", "client_secret", "client_id"):
        valor = segredos.get(chave)
        if isinstance(valor, str) and valor:
            texto = texto.replace(valor, "***")
    return texto


def _mensagem_erro_upload(err: Exception, info_token: dict) -> str:
    if isinstance(err, HttpError):
        status = getattr(err.resp, "status", "?")
        dica = _DICAS_HTTP.get(status, "erro da API do YouTube; consulte o código HTTP")
        return f"❌ Upload: YouTube respondeu HTTP {status}: {dica}."
    return _redigir(f"❌ Upload: falha ao publicar no YouTube ({type(err).__name__}: {err}).", info_token)


def _registrar_status(
    estado: dict,
    roteiro_hash: str,
    status: str,
    video_id: str = "",
    midias: Optional[list] = None,
    publish_at: Optional[str] = None,
) -> None:
    registro = {"status": status}
    if video_id:
        registro["video_id"] = video_id
    if publish_at:
        registro["publish_at"] = publish_at
    if midias:
        registro["midias"] = midias  # proveniencia (fonte/autor/id/licenca) das midias usadas
    estado["publicacoes"][roteiro_hash] = registro
    _salvar_estado_publicacao(estado)


def _autores_pexels(midias: Optional[list]) -> list[str]:
    autores: list[str] = []
    for midia in midias or []:
        if not isinstance(midia, dict) or midia.get("fonte") != "Pexels":
            continue
        autor = midia.get("autor")
        if isinstance(autor, str) and autor.strip() and autor not in autores:
            autores.append(autor)
    return autores


def montar_creditos_pexels(midias: Optional[list], limite: int) -> str:
    """Bloco de créditos Pexels (um autor por linha, sem repetir). Vazio sem mídia Pexels.
    Corta autores do fim se o bloco passar de `limite` bytes UTF-8; o link fica sempre."""
    if not any(isinstance(m, dict) and m.get("fonte") == "Pexels" for m in midias or []):
        return ""
    linhas = [f"Vídeos: {autor} (Pexels)" for autor in _autores_pexels(midias)]
    while linhas and len("\n".join([*linhas, PEXELS_CREDITO_LINK]).encode("utf-8")) > limite:
        linhas.pop()
    if len(PEXELS_CREDITO_LINK.encode("utf-8")) > limite:
        return ""
    return "\n".join([*linhas, PEXELS_CREDITO_LINK])


def montar_descricao(roteiro: str, midias: Optional[list]) -> str:
    base = YOUTUBE_DESCRICAO_TEMPLATE.format(roteiro=roteiro)
    bytes_base = len(base.encode("utf-8"))
    creditos = montar_creditos_pexels(
        midias, YOUTUBE_DESCRICAO_MAX - bytes_base - len("\n\n".encode("utf-8"))
    )
    return f"{base}\n\n{creditos}" if creditos else base


def _validar_metadados(titulo: str, descricao: str, tags: list[str]) -> None:
    erros = []
    if not titulo.strip():
        erros.append("título vazio")
    if len(titulo) > 100:
        erros.append(f"título com {len(titulo)} caracteres (máximo 100)")
    tamanho_descricao = len(descricao.encode("utf-8"))
    if tamanho_descricao > YOUTUBE_DESCRICAO_MAX:
        erros.append(f"descrição com {tamanho_descricao} bytes UTF-8 (máximo {YOUTUBE_DESCRICAO_MAX})")
    if any(not isinstance(tag, str) for tag in tags):
        erros.append("tags devem ser textos")
    else:
        tamanho_tags = sum(len(tag) for tag in tags)
        if tamanho_tags > 500:
            erros.append(f"tags com {tamanho_tags} caracteres (máximo 500)")
    if erros:
        raise ValueError("Metadados inválidos: " + "; ".join(erros) + ".")


def fazer_upload_youtube(
    caminho_video: str,
    titulo: str,
    roteiro: str,
    midias: Optional[list] = None,
    modo: Optional[str] = None,
    publish_at: Optional[str] = None,
) -> ResultadoPublicacao:
    """Insere o vídeo no YouTube e retorna seu ID e estado efetivo.

    `midias` (opcional): lista de dicts de proveniência gravada no estado."""
    print("🚀 [4/4] Enviando o vídeo para o YouTube Shorts...")

    modo = obter_modo_publicacao(modo)
    if modo == "scheduled":
        publish_at = publish_at or calcular_publish_at()
        publish_at = _normalizar_publish_at(publish_at)
    elif publish_at is not None:
        raise ValueError("publish_at só pode ser informado no modo scheduled.")

    roteiro_hash = hashlib.sha256(roteiro.encode("utf-8")).hexdigest()
    estado = _carregar_estado_publicacao()
    publicacao = estado["publicacoes"].get(roteiro_hash)
    if isinstance(publicacao, dict) and publicacao.get("status") in {"PUBLICADO", "AGENDADO", "PRIVADO"}:
        video_id = publicacao.get("video_id")
        if not video_id:
            raise RuntimeError(
                f"❌ Upload: estado {publicacao.get('status')} sem ID de vídeo em {ESTADO_PUBLICACAO_PATH}."
            )
        status_existente = publicacao["status"]
        publish_at_existente = publicacao.get("publish_at")
        if status_existente == "AGENDADO" and not publish_at_existente:
            raise RuntimeError(
                f"❌ Upload: estado AGENDADO sem publish_at em {ESTADO_PUBLICACAO_PATH}."
            )
        if status_existente == "AGENDADO":
            try:
                publish_at_existente = _normalizar_publish_at(publish_at_existente)
            except ValueError as err:
                raise RuntimeError(
                    f"❌ Upload: publish_at inválido no estado AGENDADO de {ESTADO_PUBLICACAO_PATH}."
                ) from err
        conflito = status_existente == "AGENDADO" and publish_at_existente != publish_at
        descricao_skip = (
            "já existe um agendamento com horário diferente"
            if conflito else f"roteiro já está {status_existente}"
        )
        print(f"⏭️ {descricao_skip} (ID: {video_id}); upload ignorado.")
        return ResultadoPublicacao(
            str(video_id), status_existente, publish_at_existente, reutilizada=True,
            colisao_agendamento=conflito,
        )
    if isinstance(publicacao, dict) and publicacao.get("status") == "EM_ANDAMENTO":
        aviso = (
            f"⚠️ Upload: publicação anterior deste roteiro ficou EM_ANDAMENTO (hash {roteiro_hash[:12]}). "
            "O vídeo pode já estar no YouTube; não republicando. Verifique o canal e reconcilie "
            f"manualmente {ESTADO_PUBLICACAO_PATH} como PUBLICADO, AGENDADO (inclua publish_at), "
            "PRIVADO, ou remova a entrada somente após confirmar que o vídeo não existe no canal."
        )
        print(aviso)
        raise RuntimeError(aviso)

    if not os.path.isfile(caminho_video):
        raise RuntimeError(f"❌ Upload: arquivo de vídeo não encontrado: {caminho_video}")
    if os.path.getsize(caminho_video) == 0:
        raise RuntimeError(f"❌ Upload: arquivo de vídeo vazio: {caminho_video}")

    token_json_str = os.environ.get("YOUTUBE_TOKEN_JSON")
    if not token_json_str:
        raise RuntimeError("❌ Upload: variável de ambiente YOUTUBE_TOKEN_JSON não configurada.")

    try:
        info_token = json.loads(token_json_str)
    except json.JSONDecodeError as err:
        raise RuntimeError(f"❌ Upload: YOUTUBE_TOKEN_JSON não é um JSON válido ({err}).") from err

    plano = criar_plano_publicacao(titulo, roteiro, midias, modo, publish_at)

    _registrar_status(estado, roteiro_hash, "EM_ANDAMENTO")
    try:
        credentials = Credentials.from_authorized_user_info(info_token)
        youtube = build("youtube", "v3", credentials=credentials)

        media = MediaFileUpload(caminho_video, chunksize=-1, resumable=True)
        body = plano["body"]
        request = youtube.videos().insert(part=",".join(body.keys()), body=body, media_body=media)
        resposta = request.execute()
        video_id = resposta["id"]
    except Exception as err:
        mensagem = _mensagem_erro_upload(err, info_token)
        if not isinstance(err, HttpError):
            # Timeout/conexão: o vídeo pode ter subido. Mantém EM_ANDAMENTO para
            # bloquear republicação até reconciliação manual com o canal.
            mensagem += " Resultado do upload AMBÍGUO: estado mantido EM_ANDAMENTO; confira o canal antes de rodar de novo."
            raise RuntimeError(mensagem) from None
        try:
            _registrar_status(estado, roteiro_hash, "FALHA")
        except RuntimeError as err_estado:
            mensagem += f" Além disso: {err_estado}"
        raise RuntimeError(mensagem) from None

    status_api = resposta.get("status")
    privacidade = status_api.get("privacyStatus") if isinstance(status_api, dict) else None
    publish_at_api = status_api.get("publishAt") if isinstance(status_api, dict) else None
    try:
        publish_at_api = _normalizar_publish_at(publish_at_api)
    except ValueError:
        publish_at_api = None
    if privacidade == "public":
        status_final = "PUBLICADO"
        publish_at_final = None
    elif (
        modo == "scheduled"
        and privacidade == "private"
        and isinstance(publish_at_api, str)
        and publish_at_api == plano["publish_at"]
    ):
        status_final = "AGENDADO"
        publish_at_final = plano["publish_at"]
    else:
        status_final = "PRIVADO"
        publish_at_final = None

    _registrar_status(estado, roteiro_hash, status_final, video_id, midias, publish_at_final)
    if status_final == "PUBLICADO":
        print(f"✅ Sucesso! Vídeo publicado com o ID: {video_id}")
    elif status_final == "AGENDADO":
        print(f"✅ Vídeo agendado para {publish_at_final} (ID: {video_id}).")
    else:
        print(f"🔒 Vídeo enviado como privado (ID: {video_id}).")
    return ResultadoPublicacao(video_id, status_final, publish_at_final)
