# Backlog de Issues - Bot Shorts YT

Este documento agrupa e lista o índice de issues granulares divididas a partir da arquitetura e componentes do projeto **Bot Shorts YT**, com o objetivo de otimizar a organização, rastreabilidade e performance de desenvolvimento futuro, preservando 100% do conteúdo técnico, serviços e salvaguardas.

## Índice de Issues

| ID | Título da Issue | Descrição Resiliente / Componentes |
|---|---|---|
| [BOT-01](./01-pipeline-orchestrator.md) | Orquestrador Principal do Pipeline | `bot_main.py`, coordenação geral do fluxo (roteiro $\to$ TTS $\to$ mídia $\to$ renderização $\to$ validação $\to$ upload). |
| [BOT-02](./02-script-service.md) | Geração e Validação de Roteiros | `services/script_service.py`, integração com Gemini, construção de prompts, retentativas automáticas para falhas temporárias. |
| [BOT-03](./03-tts-service.md) | Serviço de Narração TTS | `services/tts_service.py`, uso de `edge-tts` (vozes online do Microsoft Edge), gratuidade e ausência de chaves pagas. |
| [BOT-04](./04-media-pexels-service.md) | Seleção de Mídia e B-roll Pexels | `services/media_service.py`, busca contextual no Pexels, controle de downloads, cache e histórico contra repetição de mídias. |
| [BOT-05](./05-video-composition-service.md) | Transcrição e Renderização de Vídeo | `services/video_service.py`, transcrição da narração, sincronização de legendas, montagem de vídeo vertical (1080x1920) e B-roll. |
| [BOT-06](./06-pre-upload-validation.md) | Validação Técnica Pré-upload | Checagem de existência, tamanho não vazio, resolução exata 1080x1920, presença de áudio e duração positiva antes da publicação. |
| [BOT-07](./07-youtube-service-state.md) | Serviço do YouTube e Persistência | `services/youtube_service.py`, autenticação YouTube Data API, verificação de hash SHA-256 do roteiro em `estado_publicacao.json`. |
| [BOT-08](./08-github-actions-automation.md) | Automação e Runner Efêmero | `.github/workflows/agendador.yml`, agendamento diário (18:00 UTC), persistência via commit/push de `media_history.json`, cache e estado. |
| [BOT-09](./09-unit-test-suite.md) | Suíte de Testes e Mocks | Diretório `tests/`, execução de testes unitários e mocks para Pexels, YouTube e serviços de pipeline. |
