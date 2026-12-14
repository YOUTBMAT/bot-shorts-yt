# Automação de YouTube Shorts

Bot que cria e publica vídeos curtos: gera um roteiro, produz a narração, monta um vídeo vertical com legendas sincronizadas e B-roll, valida o arquivo final e publica pela YouTube Data API.

## Arquitetura

`bot_main.py` orquestra o pipeline. Cada etapa fica em um serviço Python:

- `services/script_service.py`: gera e valida roteiros com Gemini, com retentativas e lista de modelos (`GEMINI_MODELS`).
- `services/editorial.py`: histórico de roteiros (`historico_roteiros.json`) para evitar repetição.
- `services/tts_service.py`: narração com `edge-tts` (gratuito, sem chave de API; voz padrão `pt-BR-AntonioNeural`, troque com `TTS_VOICE`).
- `services/media_service.py`: B-roll contextual do Pexels (com cache e histórico) e fallback local. Veja `docs/ASSETS.md`.
- `services/video_service.py`: transcrição (faster-whisper), legendas sincronizadas e render do vídeo vertical. As legendas são desenhadas com **Pillow** (não usa ImageMagick); precisa de fontes DejaVu.
- `services/qa_audiovisual.py`: QA audiovisual do render.
- `services/youtube_service.py`: estado de publicação, autenticação e upload.
- `services/metricas.py`: acumula métricas de cada execução em `metricas.json`. Veja `docs/METRICAS.md`.

O B-roll vem do Pexels quando `PEXELS_API_KEY` existe. Sem resultado adequado, o serviço usa a biblioteca local e, por último, `fundo.mp4`.

## Validação e QA

Antes do upload o vídeo precisa: existir e não estar vazio, ter **1080 × 1920**, ter áudio, duração positiva e no máximo a duração de um Short, e passar no QA audiovisual (incluindo legendas sincronizadas). Vídeo reprovado não é publicado.

## Estado e persistência

`estado_publicacao.json` guarda, por hash SHA-256 do roteiro, um dos estados:

- `EM_ANDAMENTO`: upload iniciado, resultado desconhecido. O bot recusa republicar até alguém reconciliar (`docs/OPERACAO.md`).
- `PUBLICADO`: com o ID do vídeo. O mesmo roteiro não é enviado de novo.
- `AGENDADO`: com ID e `publish_at` UTC; o mesmo roteiro permanece idempotente.
- `PRIVADO`: upload privado sem horário; o mesmo roteiro permanece idempotente.
- `FALHA`: o upload falhou com erro conhecido.

O job `publicar` do workflow `.github/workflows/agendador.yml` faz commit e push (mensagem "Persist bot publication state") **somente** de `media_history.json`, `estado_publicacao.json`, `historico_roteiros.json` e `metricas.json`. O `cache/pexels` **não** vai para o git: ele é guardado com `actions/cache`. `run_summary.json` vai como artifact `run-summary` (14 dias).

## Workflow (GitHub Actions)

Roda todo dia às 18:00 UTC (15:00 em Brasília) no modo `scheduled` e manualmente (`workflow_dispatch`, com as opções `dry_run` e `publication_mode`). O vídeo é agendado por padrão para 18:00 em `America/Sao_Paulo`, com 24 horas de antecedência mínima. Jobs:

1. `testes`: instala dependências e roda `python -m unittest discover -s tests -v`.
2. `publicar`: depende de `testes`; roda o bot, persiste o estado e anexa o resumo.
3. `alerta`: se algo falhar, abre ou comenta a issue "Falha na publicação diária".

## Dry-run

`python bot_main.py --dry-run` (ou `DRY_RUN=1`) gera e valida o vídeo, mas não faz upload nem altera `estado_publicacao.json`. Detalhes em `docs/OPERACAO.md`.

## Início rápido

```sh
python -m pip install -r requirements.txt
python bot_main.py --check
python bot_main.py --dry-run
python -m unittest discover -s tests -v
```

Nunca adicione credenciais ao repositório.
`.env.example` lista as variáveis aceitas, incluindo o webhook opcional `SHORTS_WEBHOOK_URL`; o bot não carrega arquivos `.env` automaticamente. Configure-as no ambiente do processo. Veja `docs/SETUP.md`.

## Documentação

- `docs/SETUP.md`: instalação local, secrets, token OAuth, quotas, troubleshooting.
- `docs/OPERACAO.md`: dry-run, resumo da execução, reconciliar `EM_ANDAMENTO`, renovar token.
- `docs/ASSETS.md`: `fundo.mp4` (Git LFS), `musica.mp3`, cache.
- `docs/METRICAS.md`: métricas e metas propostas.
- `docs/MIDIA_LICENCAS.md`: licenças das mídias.
- `docs/DEPENDENCIAS.md`: dependências.
