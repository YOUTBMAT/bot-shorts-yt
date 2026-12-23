# Operação do bot de Shorts

## Dry-run
- Local: `.venv\Scripts\python bot_main.py --dry-run` (ou `DRY_RUN=1`). Gera e valida o vídeo, sem upload e sem alterar `estado_publicacao.json`.
- No GitHub: Actions > "Publicar Shorts Diario" > Run workflow > marque `dry_run`. O vídeo (`video_final.mp4`) vai no artifact `run-summary`.

## Onde ver o resumo
- `run_summary.json` (raiz do repo na execução): resultado, etapas, categoria do erro (rede/quota/credencial/render/validacao/conteudo/desconhecido), tentativas, duração. A etapa `🎬 Render` inclui `duracoes_subetapas_s` para busca/seleção Pexels, download dos clipes, transcrição Whisper e composição/encode. Mensagens passam por redação (strings longas parecidas com token viram `[REDIGIDO]`).
- No GitHub: aba da execução > Summary (tabela com resultado, etapa que falhou e causa provável) e o artifact `run-summary` (14 dias).
- Falhas abrem ou comentam a issue "Falha na publicação diária" (job `alerta`); issue fechada é reaberta.

## Reconciliar EM_ANDAMENTO
Um roteiro fica `EM_ANDAMENTO` em `estado_publicacao.json` quando o upload começou e o resultado é desconhecido. O bot recusa republicar até você decidir.
1. Pegue o hash citado no erro (12 primeiros caracteres) e abra o canal no YouTube Studio.
2. Vídeo existe: registre `PUBLICADO` se está público, `AGENDADO` com `publish_at` UTC se está agendado, ou `PRIVADO` se está privado.
3. Vídeo não existe: apague a entrada do hash (o bot tentará de novo).
4. Faça commit do arquivo na branch principal.

## Publicação privada e agendada
- O cron usa `scheduled`; no `workflow_dispatch`, escolha `scheduled`, `private` ou `public`. Localmente, `SHORTS_PUBLICATION_MODE` aceita os mesmos modos e o padrão é `scheduled`; defina `public` explicitamente para upload público imediato.
- `scheduled` envia o vídeo como privado com `publishAt` UTC, calculado para `SHORTS_PUBLISH_TIME` (padrão 18:00 em `America/Sao_Paulo`) e pelo menos `SHORTS_PUBLISH_MIN_LEAD_HOURS` no futuro (padrão 24 horas). H8 avisa com o link e os horários local e UTC.
- `AGENDADO` e `PRIVADO` são estados terminais por hash, assim como `PUBLICADO`: executar de novo o mesmo roteiro não faz novo upload. Se o mesmo hash já estiver agendado no horário solicitado, o bot não envia outro vídeo; se o horário divergir, também bloqueia o upload e registra o conflito em `run_summary.json`.
- Para vetar um agendamento, apague/cancele o vídeo pelo YouTube Studio; **não edite nem remova a entrada `AGENDADO`**. O estado continua sendo um bloqueio de idempotência e não é sincronizado com mudanças manuais no Studio. Para reenviar deliberadamente, primeiro confirme o cancelamento no Studio e só então reconcilie manualmente o hash.
- Projetos Google Cloud/YouTube API não verificados podem ser forçados pelo YouTube a enviar vídeos como privados, mesmo quando o modo pede publicação pública ou agendamento. Confira a visibilidade e a data no Studio; `PRIVADO` no estado indica que a API não confirmou o agendamento.
- O token continua usando somente `youtube.upload`; o bot não chama `videos.update`. Para alterar ou liberar manualmente um vídeo, use o YouTube Studio.

## Upload ambíguo
Timeout ou queda de conexão durante o upload mantém `EM_ANDAMENTO` de propósito (o vídeo pode ter subido). Confira o canal (inclusive vídeos em processamento) antes de reconciliar como acima. Nunca remova a entrada sem conferir: isso pode duplicar o vídeo.

## Token OAuth (YOUTUBE_TOKEN_JSON)
- O secret guarda o JSON autorizado, com `refresh_token`. O access token renova sozinho a cada execução.
- O refresh token deixa de valer se: o app OAuth está em modo "Testing" no Google Cloud (expira em 7 dias), você revogou o acesso, ficou 6 meses sem uso ou trocou a senha com escopos sensíveis. Sintoma: categoria `credencial` com `invalid_grant`.
- Renovar: publique o app OAuth ("In production"), refaça a autorização local, gere o JSON novo e atualize o secret `YOUTUBE_TOKEN_JSON` em Settings > Secrets. Não cole o token em issues, logs ou commits.
- Escopo: o código (`services/youtube_service.py`) não define escopos; usa os do JSON do token (`Credentials.from_authorized_user_info(info_token)` sem `scopes`). Para `videos.insert` o mínimo é `https://www.googleapis.com/auth/youtube.upload`. Confira que o token foi gerado só com esse escopo e não com `youtube` ou `youtube.force-ssl` (mais amplos).
