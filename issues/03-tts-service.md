# Issue BOT-03: Serviço de Narração TTS

## Descrição
Implementar a geração de narração em áudio utilizando a biblioteca gratuita `edge-tts`, aproveitando as vozes online do Microsoft Edge sem dependência de provedores pagos.

## Escopo Técnico
- **TTS Service:** `services/tts_service.py`.
- **Integração:** Chamada à biblioteca `edge-tts` com seleção de voz configurada, gerando arquivos de áudio limpos.

## Critérios de Aceite
- [ ] Síntese de voz de alta qualidade sem necessidade de chaves de API pagas (OpenAI, ElevenLabs, Google TTS).
- [ ] Tratamento de erros na geração de áudio.
- [ ] Salvamento correto do arquivo de áudio para sincronização de legendas.
