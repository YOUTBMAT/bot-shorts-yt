# Issue BOT-05: Transcrição e Renderização de Vídeo

## Descrição
Implementar a transcrição da narração, sincronização de legendas e composição/renderização do vídeo vertical final (1080x1920) combinando áudio, B-roll e legendas.

## Escopo Técnico
- **Video Service:** `services/video_service.py`.
- **Transcrição e Legendas:** Sincronização temporal de legendas com o áudio gerado pelo TTS.
- **Renderização:** Uso de FFmpeg / ImageMagick para gerar o vídeo vertical final formatado para YouTube Shorts.

## Critérios de Aceite
- [ ] Transcrição e sincronização precisa de legendas com o áudio.
- [ ] Renderização correta do vídeo vertical em resolução 1080x1920.
- [ ] Integração adequada de B-rolls e fundo padrão.
