import asyncio
import os

import edge_tts

VOZ_PADRAO = "pt-BR-AntonioNeural"
TTS_TENTATIVAS = 3
TTS_ESPERA_SEGUNDOS = 1.0


async def gerar_audio_edge_tts(
    texto: str, caminho_saida: str, voz: str = ""
) -> bool:
    """Gera o áudio; retorna True só se o arquivo existir e não estiver vazio.

    Voz: argumento > env TTS_VOICE > padrão. Falhas de rede têm retry curto.
    """
    voz = voz or os.environ.get("TTS_VOICE", "").strip() or VOZ_PADRAO
    if not texto or not texto.strip():
        print("TTS: texto vazio.")
        return False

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
    print(f"TTS: desistindo após {TTS_TENTATIVAS} tentativas.")
    return False
