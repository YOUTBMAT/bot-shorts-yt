import asyncio
import os

import edge_tts

VOZ_PADRAO = "pt-BR-AntonioNeural"
VOZES_RESERVA_PADRAO = "pt-BR-FranciscaNeural"
TTS_TENTATIVAS = 3
TTS_ESPERA_SEGUNDOS = 1.0


def _vozes_reserva() -> list[str]:
    """Vozes reserva de env TTS_VOICES_FALLBACK (vírgula). Env vazio desliga a reserva."""
    bruto = os.environ.get("TTS_VOICES_FALLBACK", VOZES_RESERVA_PADRAO)
    return [v.strip() for v in bruto.split(",") if v.strip()]


async def _tentar_voz(texto: str, caminho_saida: str, voz: str) -> bool:
    for tentativa in range(1, TTS_TENTATIVAS + 1):
        try:
            await edge_tts.Communicate(texto, voz).save(caminho_saida)
            if not os.path.isfile(caminho_saida) or os.path.getsize(caminho_saida) == 0:
                raise RuntimeError(f"arquivo de áudio inexistente ou vazio: {caminho_saida}")
            return True
        except Exception as err:
            print(f"TTS falhou (voz '{voz}', tentativa {tentativa}/{TTS_TENTATIVAS}): {err}")
            if tentativa < TTS_TENTATIVAS:
                await asyncio.sleep(TTS_ESPERA_SEGUNDOS * tentativa)
    return False


async def gerar_audio_edge_tts(
    texto: str, caminho_saida: str, voz: str = ""
) -> bool:
    """Gera o áudio; retorna True só se o arquivo existir e não estiver vazio.

    Voz: argumento > env TTS_VOICE > padrão. Se a principal esgotar as tentativas,
    tenta as vozes de env TTS_VOICES_FALLBACK (mesmo retry). Falhas de rede têm retry curto.
    """
    voz = voz or os.environ.get("TTS_VOICE", "").strip() or VOZ_PADRAO
    if not texto or not texto.strip():
        print("TTS: texto vazio.")
        return False

    for voz_atual in [voz] + [v for v in _vozes_reserva() if v != voz]:
        if await _tentar_voz(texto, caminho_saida, voz_atual):
            print(f"TTS: áudio gerado com a voz '{voz_atual}'.")
            return True
        print(f"TTS: voz '{voz_atual}' esgotou as {TTS_TENTATIVAS} tentativas.")
    print("TTS: desistindo de todas as vozes.")
    return False
