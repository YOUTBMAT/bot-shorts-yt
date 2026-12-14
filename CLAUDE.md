# bot-shorts-yt

Bot em Python 3.14 que gera, renderiza, valida e publica YouTube Shorts.

## Comandos

- Testes: `python -m unittest discover -s tests -v`
- Validação local sem upload: `python bot_main.py --dry-run` (precisa de `GEMINI_API_KEY`, conectividade para Gemini/Edge TTS, FFmpeg e assets válidos).
- Configuração de ambiente: `docs/SETUP.md` e `.env.example`. O código não carrega `.env` automaticamente.

Nunca faça upload real durante desenvolvimento ou validação; use sempre `--dry-run`.

## Mapa dos serviços

- `bot_main.py`: orquestra roteiro → TTS → render/QA → upload; o dry-run para antes do upload.
- `services/script_service.py` e `services/editorial.py`: Gemini, validação editorial, fontes e histórico anti-repetição.
- `services/tts_service.py`: Edge TTS e vozes de reserva.
- `services/media/`: providers local/Pexels, cache, busca, score e proveniência.
- `services/video/`: transcrição Whisper, legendas Pillow, composição, áudio e validação.
- `services/youtube_service.py`: OAuth, estado idempotente e upload.
- `services/qa_audiovisual.py` e `services/metricas.py`: QA do render e métricas operacionais.

## Restrições de mudança

- Não reordene a cadeia de TTS existente nem acrescente outro provedor sem aprovação. Não use `GOOGLE_APPLICATION_CREDENTIALS`; se Google TTS for aprovado no futuro, use `GOOGLE_TTS_API_KEY`.
- Não altere o fallback de HTTP 403 do Pexels nem o aviso de região preta em `fundo.mp4`.
- Não rebaixe Python 3.14.
- Não adicione dependência de runtime sem justificativa explícita e aprovação; ferramentas de desenvolvimento ficam em `requirements-dev.txt`.
- Nunca versione credenciais, tokens ou `.env`; mantenha mudanças estruturais mínimas e atualize a documentação/testes afetados.

Consulte `melhorias-bot-shorts-yt.md` antes de implementar itens do roadmap e respeite decisões pendentes do usuário.
