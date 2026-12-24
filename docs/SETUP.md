# Setup

## Requisitos
- Python 3.14 (o CI usa 3.14), FFmpeg e fontes DejaVu.
- Git LFS (o `fundo.mp4` é versionado com LFS; veja `docs/ASSETS.md`).

## Linux
```sh
sudo apt-get install -y ffmpeg fonts-dejavu git-lfs
git lfs install && git lfs pull
python3 -m venv .venv && . .venv/bin/activate
python -m pip install -r requirements.txt
```

## Windows (PowerShell)
```powershell
winget install Gyan.FFmpeg
winget install GitHub.GitLFS
git lfs install; git lfs pull
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```
No Windows o código usa `C:/Windows/Fonts/arialbd.ttf` se não achar DejaVu, então as fontes DejaVu são opcionais (a legenda fica em Arial). Para ficar idêntica ao CI, copie `DejaVuSans-Bold.ttf` (https://dejavu-fonts.github.io/) para a pasta do projeto.

## Variáveis de ambiente
Mínimas:
- `GEMINI_API_KEY`: chave do Gemini.
- `YOUTUBE_TOKEN_JSON`: JSON de autorização OAuth (com `refresh_token`).

Opcionais:
- `YOUTUBE_API_KEY`: coleta estatísticas públicas dos vídeos já registrados em `estado_publicacao.json`, sem OAuth. Sem a chave, a coleta é ignorada e a publicação segue normalmente.
- `PEXELS_API_KEY`: ativa o B-roll do Pexels. Sem ela, usa só mídia local/`fundo.mp4`.
- `GEMINI_MODELS`: lista de modelos separados por vírgula, em ordem de tentativa. Padrão: `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite` (`DEFAULT_MODELS` em `services/script_service.py`); uma lista definida no ambiente substitui essa ordem.
- `TTS_VOICE`: voz do Edge TTS. Padrão `pt-BR-AntonioNeural`.
- `TTS_VOICES_FALLBACK`: vozes Edge TTS reserva, separadas por vírgula. Padrão `pt-BR-FranciscaNeural`; valor vazio desativa a reserva.
- `SHORTS_SCENE_QUERIES`: `1`, `true` ou `yes` para usar consultas visuais do Gemini por cena; padrão desligado. Consultas ausentes/inválidas usam o dicionário PT→EN.
- `DRY_RUN`: `1`, `true` ou `yes` para não publicar.
- `SHORTS_WEBHOOK_URL`: opcional; webhook compatível com payload JSON `content` (por exemplo, Discord) para avisos de sucesso/falha. Não envia durante `--dry-run`; falhas de notificação são avisadas no log sem interromper o pipeline.
- `SHORTS_PUBLICATION_MODE`: `public`, `private` ou `scheduled`; padrão `scheduled`. Defina `public` explicitamente para upload público imediato. O workflow também usa `scheduled` por padrão.
- `SHORTS_PUBLISH_TIME`: horário local `HH:MM` para o agendamento; padrão `18:00` em `America/Sao_Paulo`.
- `SHORTS_PUBLISH_MIN_LEAD_HOURS`: antecedência mínima do agendamento; padrão `24`.

O arquivo `.env.example` é um modelo de referência, não é carregado automaticamente pelo código. Configure as variáveis no ambiente do processo ou nos secrets/variables do GitHub Actions; nunca preencha nem versione credenciais.
No Windows, se o banco IANA de fusos não estiver instalado, o bot registra um aviso e usa UTC-03:00 para `America/Sao_Paulo`; Linux/Actions usa `zoneinfo`.

No GitHub, configure os secrets em Settings > Secrets and variables > Actions (`GEMINI_API_KEY`, `YOUTUBE_TOKEN_JSON`, `PEXELS_API_KEY` e, opcionalmente, `YOUTUBE_API_KEY` e `SHORTS_WEBHOOK_URL`).
Opcionalmente, configure as variables `SHORTS_PUBLISH_TIME` e `SHORTS_PUBLISH_MIN_LEAD_HOURS` para personalizar o horário e a antecedência usados pelo cron.
Para testar o caminho opt-in sem publicar, defina `SHORTS_SCENE_QUERIES=1` e execute `python bot_main.py --dry-run`.

## Gerar o token OAuth
1. No Google Cloud, crie um projeto, ative a YouTube Data API v3 e crie um OAuth client do tipo "Desktop app".
2. Rode o fluxo de autorização local com o escopo `https://www.googleapis.com/auth/youtube.upload` (por exemplo, `google_auth_oauthlib.flow.InstalledAppFlow.from_client_secrets_file(...).run_local_server()`), com `access_type=offline`.
3. Salve `creds.to_json()` e coloque o conteúdo no secret `YOUTUBE_TOKEN_JSON`. O código não define escopos: usa os do JSON. Não versione `token.json` (já está no `.gitignore`).
4. Publique o app OAuth ("In production"); em "Testing" o refresh token expira em 7 dias (veja `docs/OPERACAO.md`).

## Executar sem publicar
```sh
python bot_main.py --check         # valida pré-requisitos sem gerar vídeo
python bot_main.py --dry-run     # Linux
.venv\Scripts\python bot_main.py --dry-run     # Windows
```
`--check` verifica FFmpeg/ffprobe, configurações, OAuth (incluindo refresh e escopo), assets e pelo menos 1 GiB livre antes de gastar cota de geração. Ele tenta renovar o token OAuth; não publica nem gera mídia. O saldo da cota YouTube deve ser conferido no Google Cloud Console. `--dry-run` gera `video_final.mp4`, valida e para; não faz upload nem toca em `estado_publicacao.json`.

## Limites e quotas
- **YouTube Data API**: a documentação atual diz que projetos têm por padrão 100 chamadas de `videos.insert` por dia em bucket próprio (custo 1 por chamada), mais 10.000 unidades/dia para os demais métodos; reinicia à meia-noite do Pacífico. O valor antigo de ~1600 unidades por upload não consta mais nessa página. Confira a cota real no Console (Quotas). Fonte: https://developers.google.com/youtube/v3/determine_quota_cost (consultado em 2026-12-05). O bot publica 1 vídeo/dia, bem abaixo do limite.
- **Gemini**: limites por projeto (não por chave) e por modelo, em RPM, TPM e RPD; RPD reinicia à meia-noite do Pacífico. Veja os valores do seu projeto no AI Studio. Fonte: https://ai.google.dev/gemini-api/docs/rate-limits (consultado em 2026-12-05).
- **Pexels**: 200 requisições/hora e 20.000/mês por padrão (conferido em https://www.pexels.com/api/documentation/#guidelines em 2026-12-05). O cabeçalho `X-Ratelimit-Remaining` mostra o saldo do mês. O excesso volta como HTTP 429. Dá para pedir limite maior ao Pexels, mostrando o uso com atribuição.

## Rotação de credenciais
- `GEMINI_API_KEY`: crie nova chave no AI Studio, atualize o secret, apague a antiga.
- `YOUTUBE_TOKEN_JSON`: refaça a autorização e atualize o secret (`docs/OPERACAO.md`).
- `PEXELS_API_KEY`: gere nova chave no painel do Pexels, atualize o secret, revogue a antiga.
- Se uma chave vazou em log, issue ou commit, trate como comprometida e rotacione na hora.

## Troubleshooting
Mensagens reais do código (o `bot_main` envolve com o nome da etapa: `❌ <etapa>: ...`). A categoria aparece em `run_summary.json`.

| Mensagem | Causa e ação |
|---|---|
| `❌ Upload: variável de ambiente YOUTUBE_TOKEN_JSON não configurada.` | Secret ausente. Configure. |
| `❌ Upload: YOUTUBE_TOKEN_JSON não é um JSON válido (...)` | Secret colado errado. Cole o JSON inteiro. |
| `❌ Upload: YouTube respondeu HTTP <status>: ...` | Veja a dica na mensagem (cota, permissão). |
| `invalid_grant` | Refresh token expirado ou revogado. Renove (`docs/OPERACAO.md`). |
| `⚠️ Upload: publicação anterior deste roteiro ficou EM_ANDAMENTO (hash ...)` | Reconcilie em `docs/OPERACAO.md`. |
| `❌ Pexels: API Key inválida (HTTP 401)...` | Corrija `PEXELS_API_KEY`. |
| `❌ Pexels: limite de requisições excedido (HTTP 429)...` | Cota do Pexels. Espere. O bot cai para mídia local. |
| `❌ Pexels: bloqueado pelo Cloudflare (HTTP 403...` | Bloqueio do Pexels; tente depois. |
| `❌ Whisper: falha na transcrição (...)` | Modelo não baixou (rede) ou falta memória. |
| `❌ Falha ao renderizar o texto da legenda ('...') com Pillow...` | Nenhuma fonte encontrada. No Linux instale `fonts-dejavu`. |
| `❌ Vídeo de fundo '<arquivo>' não encontrado.` / `corrompido ou ilegível` | `fundo.mp4` ausente ou ponteiro LFS sem `git lfs pull`. |
| `❌ Nenhum vídeo de fundo disponível para montar os B-rolls.` | Sem Pexels e sem `fundo.mp4` válido. |
| `❌ Legendas dessincronizadas: ...` | QA reprovou o sincronismo. Rode de novo. |
| `❌ Falha na validação: dimensões incorretas ... (esperado 1080x1920)` | Render fora do formato. |
| `❌ Falha na validação: o vídeo não possui faixa de áudio ...` | Narração falhou. |
| `❌ Falha na validação: duração ... excede o máximo de Short` | Roteiro longo demais. |
| `❌ CRÍTICO: o vídeo não passou nos critérios de qualidade; upload cancelado.` | Veja a linha `❌ Falha na validação` acima dela. |
| `❌ TTS: falha ao gerar a narração com Edge TTS.` | Rede ou voz inválida em `TTS_VOICE`. |

## Limites do QA audiovisual
Opcionais. Vazio ou inválido usa o padrão e registra aviso no log. Lidos a cada verificação.

| Variável | Padrão | Efeito |
|---|---|---|
| `QA_DURACAO_MIN` / `QA_DURACAO_MAX` | 15 / 60 | Faixa de duração-alvo; fora dela é aviso (erro de 1 a 180 s continua fixo) |
| `QA_FPS_MIN` / `QA_FPS_MAX` | 24 / 60 | FPS aceito; fora dela é erro |
| `QA_PRETO_MAX_S` | 1 | Maior trecho preto contínuo (s) antes de erro |
| `QA_PRETO_MAX_FRACAO` | 0.10 | Fração máxima do vídeo em preto (0 a 1) |
| `QA_SILENCIO_MAX_S` | 2 | Maior silêncio contínuo (s) antes de erro |
