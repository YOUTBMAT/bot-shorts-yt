"""MediaManager (seleção/histórico) e fábrica `_criar_media_manager`."""

import os
import random
import time
from typing import Dict, List, Optional

from models.media import ArquivoEstadoInvalidoError, MediaItem, escrever_json_atomico, ler_json_versionado
from services.media.base import MediaProvider
from services.media.constantes import MEDIA_FALLBACKS_TAMANHO, MEDIA_HISTORICO_PATH, MEDIA_HISTORICO_TAMANHO, MEDIA_MAX_TENTATIVAS, PEXELS_API_KEY_ENV_VAR, VERSAO_ARQUIVOS_ESTADO
from services.media.local import LocalMediaProvider
from services.media.pexels_api import PexelsMediaProvider


class MediaManager:
    """Escolhe automaticamente um vídeo de fundo, decidindo QUAL provider
    consultar e mantendo o histórico de uso entre execuções (para evitar
    repetir os últimos usados). Não conversa com disco nem com APIs
    diretamente — só com um `MediaProvider`.

    Recebe um provider primário e, opcionalmente, um provider de fallback.
    Se o primário falhar (lista vazia, exceção, validação de todos os
    candidatos falhando — ex.: Pexels indisponível), cai automaticamente
    para o fallback sem interromper o workflow (ver `escolher_video()`).
    O usuário final nunca percebe a troca — só um aviso no log.
    """

    def __init__(
        self,
        provider: Optional[MediaProvider] = None,
        provider_fallback: Optional[MediaProvider] = None,
        arquivo_historico: str = MEDIA_HISTORICO_PATH,
    ) -> None:
        self.provider = provider or LocalMediaProvider()
        self.provider_fallback = provider_fallback
        self.arquivo_historico = arquivo_historico
        self._historico: List[str] = self._carregar_historico()
        # Lembra de qual provider cada arquivo veio, para que `descartar()`
        # chame o `.descartar()` do provider certo (ex.: invalidar cache do
        # Pexels), sem o chamador precisar saber a origem.
        self._origem: Dict[str, MediaProvider] = {}
        self.usados_nesta_execucao: List[str] = []
        self.caminhos_pendentes: List[str] = []
        self.timeline_broll: List[dict] = []
        self.duracoes_render_s: Dict[str, float] = {
            "busca_selecao_pexels": 0.0,
            "download_clipes": 0.0,
            "transcricao_whisper": 0.0,
            "composicao_encode": 0.0,
        }

    # --- histórico / diversidade (inalterado desde a Fase 5) --------------
    def _carregar_historico(self) -> List[str]:
        """Formato atual: {"versao": 1, "itens": [...], "fallbacks": [...]}; formato antigo: lista
        simples (migrada ao salvar). Arquivo corrompido levanta erro claro: histórico vazio
        silencioso repetiria mídias já usadas."""
        self._fallbacks: List[dict] = []
        dados, versao = ler_json_versionado(self.arquivo_historico, "Histórico de mídia", VERSAO_ARQUIVOS_ESTADO)
        if dados is None:
            return []
        if versao == 0:
            itens = dados
        else:
            itens = dados.get("itens") if isinstance(dados, dict) else None
            fallbacks = dados.get("fallbacks", [])
            if isinstance(fallbacks, list):
                self._fallbacks = [f for f in fallbacks if isinstance(f, dict)]
        if not isinstance(itens, list):
            raise ArquivoEstadoInvalidoError(f"Histórico de mídia: formato inválido em '{self.arquivo_historico}'.")
        return [str(item) for item in itens]

    def _salvar_historico(self) -> None:
        try:
            escrever_json_atomico(
                self.arquivo_historico,
                {
                    "versao": VERSAO_ARQUIVOS_ESTADO,
                    "itens": self._historico[-MEDIA_HISTORICO_TAMANHO:],
                    "fallbacks": self._fallbacks[-MEDIA_FALLBACKS_TAMANHO:],
                },
            )
        except OSError as err:
            print(f"⚠️ Não foi possível salvar '{self.arquivo_historico}' ({err}); seguindo sem ele.")

    def proveniencia(self, caminhos: List[str]) -> List[dict]:
        """Proveniência (fonte/autor/id/licença) das mídias remotas entre `caminhos`, para
        passar como `midias` a `fazer_upload_youtube`. Mídia local entra só com o caminho."""
        resultado: List[dict] = []
        for caminho in caminhos:
            origem = self._origem.get(caminho)
            fonte = origem.proveniencia_de(caminho) if hasattr(origem, "proveniencia_de") else None
            resultado.append(fonte or {"fonte": "local", "caminho": caminho})
        return resultado

    def obter_analise_pretos(self, caminho: str, duracao: float) -> Optional[List[dict]]:
        for provider in (self.provider, self.provider_fallback):
            if isinstance(provider, PexelsMediaProvider):
                return provider.obter_analise_pretos(caminho, duracao)
        return None

    def salvar_analise_pretos(self, caminho: str, duracao: float, intervalos: List[dict]) -> None:
        for provider in (self.provider, self.provider_fallback):
            if isinstance(provider, PexelsMediaProvider):
                provider.salvar_analise_pretos(caminho, duracao, intervalos)
                return

    def _registrar_uso(self, caminho: str) -> None:
        self._historico.append(caminho)
        self._historico = self._historico[-MEDIA_HISTORICO_TAMANHO:]
        self._salvar_historico()

    def confirmar_uso(self, caminho: str) -> None:
        """Marca definitivamente um arquivo como usado no histórico
        persistente. Só deve ser chamado por quem sabe que a mídia foi
        REALMENTE aceita pelo pipeline (ex.: `criar_video()` terminou com
        sucesso) — nunca no momento em que ela é apenas sorteada/validada.

        `escolher_video()`/`escolher_imagem()` deliberadamente NÃO chamam
        isto sozinhos: escolher é só "candidatar-se"; confirmar é quem
        decide que o resultado final ficou pronto. Isso evita que uma
        mídia sorteada mas descartada por falha de renderização (ver
        `FundoInvalidoError` em `escolher_fundo_e_criar_video()`) polua o
        histórico como se tivesse sido usada de verdade."""
        self._registrar_uso(caminho)
        self.usados_nesta_execucao.append(caminho)

    def registrar_usos_pendentes(self, caminhos: List[str]) -> None:
        """Mantém proveniência da renderização em memória até o QA decidir o commit."""
        self.caminhos_pendentes = list(caminhos)
        self.usados_nesta_execucao = list(caminhos)

    def confirmar_usos_pendentes(self) -> None:
        """Persiste os fundos e fallbacks de uma renderização aprovada pelo QA."""
        if not self.caminhos_pendentes:
            return
        self._historico.extend(self.caminhos_pendentes)
        self._historico = self._historico[-MEDIA_HISTORICO_TAMANHO:]
        self._salvar_historico()
        self.caminhos_pendentes = []

    # --- escolha ------------------------------------------------------------
    def escolher_video(self, contexto: Optional[str] = None) -> str:
        """Escolhe um vídeo de fundo via o provider primário; se ele
        falhar por qualquer motivo (indisponibilidade, API Key inválida,
        timeout, nenhum candidato válido...), cai para o provider de
        fallback (tipicamente `LocalMediaProvider`) sem propagar o erro —
        só loga um aviso. Se não houver fallback (ou o fallback for o
        próprio primário), o erro sobe normalmente.

        IMPORTANTE: escolher NÃO marca a mídia como usada no histórico —
        isso só acontece quando quem chamou confirma o sucesso real via
        `confirmar_uso()` (ver docstring do método). Escolher é reversível
        (pode ser seguido de `descartar()`); confirmar não é."""
        try:
            return self._escolher_de(self.provider, contexto)
        except Exception as err:
            if self.provider_fallback is None or self.provider_fallback is self.provider:
                raise
            print(
                f"⚠️ Provedor de mídia primário ({type(self.provider).__name__}) falhou "
                f"({err}); usando {type(self.provider_fallback).__name__} como fallback."
            )
            return self._escolher_de(self.provider_fallback, contexto)

    def escolher_videos(self, contexto: Optional[str], quantidade: int) -> List[str]:
        """Como `escolher_video()`, mas devolve até `quantidade` caminhos
        (usado pelos múltiplos B-rolls de um mesmo Short — Fase 4; ver
        `escolher_fundo_e_criar_video()`).

        Prioriza SEMPRE um vídeo ainda não escolhido nesta mesma chamada,
        tentando primeiro o provider primário e, se ele não render nada
        inédito (esgotado ou indisponível), o fallback — só repete um
        caminho já escolhido nesta chamada quando NENHUM dos dois
        providers tem mais nada de novo a oferecer (reutilizar é o último
        recurso, nunca o primeiro). Nunca levanta exceção se já conseguiu
        pelo menos 1 vídeo válido; só levanta se não conseguir nenhum."""
        escolhidos: List[str] = []
        primario_disponivel = True

        for _ in range(max(1, quantidade)):
            ja_escolhidos = set(escolhidos)
            candidato: Optional[str] = None
            candidato_repetido: Optional[str] = None
            obtido: Optional[str] = None

            if primario_disponivel:
                try:
                    obtido = self._escolher_de(self.provider, contexto, excluir=ja_escolhidos)
                except Exception as err:
                    primario_disponivel = False
                    nome_fallback = (
                        type(self.provider_fallback).__name__ if self.provider_fallback else "nenhum fallback"
                    )
                    print(
                        f"⚠️ Provedor de mídia primário ({type(self.provider).__name__}) falhou "
                        f"({err}); usando {nome_fallback} para os B-rolls restantes."
                    )
                else:
                    if obtido in ja_escolhidos:
                        # Só repetição disponível no primário: guarda como
                        # última alternativa e tenta achar algo inédito no
                        # fallback antes de aceitar a repetição.
                        candidato_repetido = obtido
                    else:
                        candidato = obtido

            if candidato is None and self.provider_fallback is not None and self.provider_fallback is not self.provider:
                try:
                    obtido = self._escolher_de(self.provider_fallback, contexto, excluir=ja_escolhidos)
                except Exception as err:
                    print(
                        f"⚠️ Provedor de mídia fallback ({type(self.provider_fallback).__name__}) "
                        f"falhou ao buscar B-rolls ({err})."
                    )
                    obtido = None
                if obtido is not None:
                    if obtido in ja_escolhidos:
                        candidato_repetido = candidato_repetido or obtido
                    else:
                        candidato = obtido

            if candidato is None:
                candidato = candidato_repetido  # nada inédito em lugar nenhum; reaproveita

            if candidato is None:
                if escolhidos:
                    break  # já temos ao menos 1 vídeo válido; segue com o que tem
                raise RuntimeError("Nenhum provedor de mídia retornou vídeos válidos para os B-rolls.")

            escolhidos.append(candidato)

        return escolhidos

    def escolher_videos_fallback(self, contexto: Optional[str]) -> List[str]:
        """Lista e valida todos os candidatos locais de último recurso, sem limite de tentativas."""
        provider = self.provider_fallback
        if provider is None or provider is self.provider:
            provider = self.provider if isinstance(self.provider, LocalMediaProvider) else None
        if provider is None:
            return []
        try:
            candidatos = list(provider.listar_videos(contexto))
        except Exception as err:
            print(
                f"⚠️ Provedor de mídia fallback ({type(provider).__name__}) falhou "
                f"ao listar vídeos ({err})."
            )
            return []

        validos: List[str] = []
        vistos = set()
        for candidato in candidatos:
            if candidato.caminho in vistos:
                continue
            vistos.add(candidato.caminho)
            try:
                valido = provider.validar_video(candidato)
            except Exception as err:
                print(
                    f"⚠️ Provedor de mídia fallback ({type(provider).__name__}) falhou "
                    f"ao validar '{candidato.caminho}' ({err})."
                )
                continue
            if valido:
                self._origem[candidato.caminho] = provider
                validos.append(candidato.caminho)
            else:
                print(
                    f"⚠️ Vídeo '{candidato.caminho}' não passou na validação "
                    f"via fallback {type(provider).__name__}."
                )
        if not validos:
            print(f"⚠️ Provedor de mídia fallback ({type(provider).__name__}) sem vídeos válidos.")
        return validos

    def _escolher_de(
        self, provider: MediaProvider, contexto: Optional[str], excluir: Optional[set] = None
    ) -> str:
        candidatos = list(provider.listar_videos(contexto))
        if not candidatos:
            raise RuntimeError(f"{type(provider).__name__} não retornou nenhum vídeo candidato.")

        if excluir:
            inedito = [item for item in candidatos if item.caminho not in excluir]
            if inedito:
                # Só restringe à lista inédita se sobrar algo — se TODOS os
                # candidatos já foram escolhidos antes nesta mesma
                # chamada, é preferível reaproveitar um deles (Fase 4:
                # "reutilizar vídeos somente quando necessário") a travar
                # o pipeline por falta de mídia inédita.
                candidatos = inedito

        random.shuffle(candidatos)
        no_historico = set(self._historico)
        ordem = sorted(candidatos, key=lambda item: item.caminho in no_historico)

        tentativas = 0
        for candidato in ordem:
            if tentativas >= MEDIA_MAX_TENTATIVAS:
                break
            tentativas += 1
            if provider.validar_video(candidato):
                # Só registra QUAL provider forneceu o candidato (para
                # `descartar()` saber a quem delegar). NÃO marca como usado
                # aqui — ver `confirmar_uso()`.
                self._origem[candidato.caminho] = provider
                return candidato.caminho
            print(f"⚠️ Vídeo '{candidato.caminho}' não passou na validação; tentando outro.")

        raise RuntimeError(
            f"Nenhum dos {tentativas} vídeo(s) testado(s) via {type(provider).__name__} "
            f"passou na validação."
        )

    # --- B-roll contextual por trecho (Fase 2) ------------------------------
    def escolher_video_contextual(
        self,
        texto: str,
        duracao_alvo: float,
        excluir: Optional[set] = None,
        contexto: str = "",
        consultas_visuais_en: Optional[List[str]] = None,
    ) -> Optional[str]:
        candidatos = self.escolher_videos_contextuais(
            texto, duracao_alvo, excluir, contexto, consultas_visuais_en
        )
        return candidatos[0] if candidatos else None

    def escolher_videos_contextuais(
        self,
        texto: str,
        duracao_alvo: float,
        excluir: Optional[set] = None,
        contexto: str = "",
        consultas_visuais_en: Optional[List[str]] = None,
    ) -> List[str]:
        """Como `escolher_video()`, mas pede candidatos relevantes para um
        TRECHO específico (Fase 2 — B-roll contextual), não para o
        roteiro inteiro (`MediaProvider.listar_videos_contextual`).

        Ao contrário de `escolher_video()`/`escolher_videos()`, NUNCA
        levanta exceção: se nem o provider primário nem o de fallback
        conseguirem nada, devolve uma lista vazia e quem chamou decide o próximo
        passo (ver `_montar_fundo_multiplo()`, que cai para um pool de
        reserva ou reaproveita o último B-roll que funcionou — item 21
        da Fase 2: resiliência do pipeline é um requisito absoluto,
        mesmo que a busca contextual falhe por completo).

        `excluir` é só preferência de diversidade (item 10): candidatos
        nesse conjunto são despriorizados, nunca descartados — melhor
        reutilizar um vídeo bom do que usar um irrelevante. Retorna todos
        os candidatos validados na ordem de relevância para que a composição
        possa aplicar sua validação visual antes de consultar o pool geral."""
        excluir = excluir or set()
        candidatos = self._tentar_contextuais(
            self.provider, texto, duracao_alvo, excluir, contexto, consultas_visuais_en
        )
        if candidatos:
            return candidatos

        if self.provider_fallback is not None and self.provider_fallback is not self.provider:
            print(
                f"⚠️ Provedor de mídia primário ({type(self.provider).__name__}) sem candidato "
                f"contextual para este trecho; tentando {type(self.provider_fallback).__name__}."
            )
            candidatos = self._tentar_contextuais(
                self.provider_fallback,
                texto,
                duracao_alvo,
                excluir,
                contexto,
                consultas_visuais_en,
            )
            if candidatos:
                return candidatos

        self._fallbacks.append({"trecho": (texto or "")[:120], "motivo": "sem candidato relevante; fundo neutro", "em": time.time()})
        return []

    def _tentar_contextual(
        self, provider: MediaProvider, texto: str, duracao_alvo: float, excluir: set, contexto: str = ""
    ) -> Optional[str]:
        candidatos = self._tentar_contextuais(provider, texto, duracao_alvo, excluir, contexto)
        return candidatos[0] if candidatos else None

    def _tentar_contextuais(
        self,
        provider: MediaProvider,
        texto: str,
        duracao_alvo: float,
        excluir: set,
        contexto: str = "",
        consultas_visuais_en: Optional[List[str]] = None,
    ) -> List[str]:
        try:
            if consultas_visuais_en:
                candidatos = list(provider.listar_videos_contextual(
                    texto,
                    duracao_alvo,
                    excluir,
                    contexto=contexto,
                    consultas_visuais_en=consultas_visuais_en,
                ))
            else:
                candidatos = list(provider.listar_videos_contextual(
                    texto, duracao_alvo, excluir, contexto=contexto
                ))
        except Exception as err:
            print(f"⚠️ {type(provider).__name__} falhou ao buscar B-roll contextual ({err}).")
            return []
        if not candidatos:
            return []

        no_historico = set(self._historico)
        # Preserva a ordem de RELEVÂNCIA que o provider já calculou (score
        # — ver `_pontuar_candidato_broll`); só usa o histórico persistente
        # entre execuções + `excluir` (diversidade dentro deste Short)
        # como desempate leve e estável, nunca reordenando por score.
        ordem = sorted(
            candidatos,
            key=lambda item: (
                item.pontuacao if item.pontuacao is not None else float("-inf"),
                item.caminho not in no_historico and item.caminho not in excluir,
            ),
            reverse=True,
        )

        caminhos: List[str] = []
        vistos = set()
        for candidato in ordem:
            if candidato.caminho in vistos:
                continue
            vistos.add(candidato.caminho)
            if provider.validar_video(candidato):
                self._origem[candidato.caminho] = provider
                caminhos.append(candidato.caminho)
                continue
            print(f"⚠️ Vídeo '{candidato.caminho}' não passou na validação; tentando outro.")

        return caminhos

    def escolher_imagem(self) -> str:
        """Preparado para uso futuro — ainda não consumido pelo pipeline
        de vídeo. Só o `LocalMediaProvider` serve imagens por enquanto
        (Pexels desta fase é só de vídeo). Mesma regra do vídeo: NÃO marca
        como usada aqui — quem consumir precisa chamar `confirmar_uso()`
        depois de aceitar a imagem de verdade."""
        provider = self.provider if isinstance(self.provider, LocalMediaProvider) else LocalMediaProvider()
        candidatos = list(provider.listar_imagens())
        if not candidatos:
            raise RuntimeError(f"❌ Nenhuma imagem encontrada em '{provider.pasta_imagens}'.")

        random.shuffle(candidatos)
        no_historico = set(self._historico)
        ordem = sorted(candidatos, key=lambda item: item.caminho in no_historico)

        tentativas = 0
        for candidato in ordem:
            if tentativas >= MEDIA_MAX_TENTATIVAS:
                break
            tentativas += 1
            if provider.validar_imagem(candidato):
                self._origem[candidato.caminho] = provider
                return candidato.caminho

        raise RuntimeError(f"❌ Nenhuma imagem válida encontrada em '{provider.pasta_imagens}'.")

    def descartar(self, caminho: str) -> None:
        """Remove um arquivo do pool desta execução (ex: passou na
        validação leve/completa mas falhou de verdade durante a
        renderização) — delega ao provider de origem (para que ele possa,
        por exemplo, invalidar o cache) e tira das listas locais dos
        providers `LocalMediaProvider` envolvidos, para não bater no mesmo
        arquivo de novo nesta execução."""
        provider_origem = self._origem.get(caminho, self.provider)
        provider_origem.descartar(MediaItem(caminho=caminho, categoria="", tipo="video"))

        for provider in {self.provider, self.provider_fallback}:
            if isinstance(provider, LocalMediaProvider) and provider._videos is not None:
                provider._videos = [item for item in provider._videos if item.caminho != caminho]

    def limpar_cache_temporario(self) -> None:
        """Chamado ao final da execução (ver `main()`): dá a chance de
        cada provider liberar espaço em disco (cache expirado, downloads
        `.part` interrompidos) — pensado para o runner efêmero do GitHub
        Actions, que não deve acumular espaço entre execuções. Providers
        sem necessidade disso (ex.: Local) simplesmente não implementam
        `limpar_cache_expirado()` e são ignorados aqui."""
        for provider in {self.provider, self.provider_fallback}:
            limpar = getattr(provider, "limpar_cache_expirado", None)
            if callable(limpar):
                try:
                    limpar()
                except Exception as err:
                    print(f"⚠️ Falha ao limpar cache de {type(provider).__name__} ({err}).")


def _criar_media_manager() -> MediaManager:
    """Decide, a partir do ambiente, quais providers usar: se
    `PEXELS_API_KEY_ENV_VAR` estiver definida, Pexels é o primário e Local
    o fallback automático; caso contrário, só Local (comportamento
    idêntico ao da Fase 5). Centraliza essa decisão aqui para que `main()`
    não precise saber nada sobre providers."""
    api_key = os.getenv(PEXELS_API_KEY_ENV_VAR)
    provider_local = LocalMediaProvider()
    if not api_key:
        return MediaManager(provider=provider_local)

    return MediaManager(
        provider=PexelsMediaProvider(api_key=api_key),
        provider_fallback=provider_local,
    )
