# Operação do bot de Shorts

## Dry-run
- Local: `.venv\Scripts\python bot_main.py --dry-run` (ou `DRY_RUN=1`). Gera e valida o vídeo, sem upload e sem alterar `estado_publicacao.json`.
- No GitHub: Actions > "Publicar Shorts Diario" > Run workflow > marque `dry_run`. O vídeo (`video_final.mp4`) vai no artifact `run-summary`.

## Onde ver o resumo
- `run_summary.json` (raiz do repo na execução): resultado, etapas, categoria do erro (rede/quota/credencial/render/validacao/conteudo/desconhecido), tentativas, duração. Mensagens passam por redação (strings longas parecidas com token viram `[REDIGIDO]`).
- No GitHub: aba da execução > Summary (tabela com resultado, etapa que falhou e causa provável) e o artifact `run-summary` (14 dias).
- Falhas abrem ou comentam a issue "Falha na publicação diária" (job `alerta`); issue fechada é reaberta.

## Reconciliar EM_ANDAMENTO
Um roteiro fica `EM_ANDAMENTO` em `estado_publicacao.json` quando o upload começou e o resultado é desconhecido. O bot recusa republicar até você decidir.
1. Pegue o hash citado no erro (12 primeiros caracteres) e abra o canal no YouTube Studio.
2. Vídeo existe: edite a entrada para `{"status": "PUBLICADO", "video_id": "<ID>"}`.
3. Vídeo não existe: apague a entrada do hash (o bot tentará de novo).
4. Faça commit do arquivo na branch principal.

## Upload ambíguo
Timeout ou queda de conexão durante o upload mantém `EM_ANDAMENTO` de propósito (o vídeo pode ter subido). Confira o canal (inclusive vídeos em processamento) antes de reconciliar como acima. Nunca remova a entrada sem conferir: isso pode duplicar o vídeo.

## Token OAuth (YOUTUBE_TOKEN_JSON)
- O secret guarda o JSON autorizado, com `refresh_token`. O access token renova sozinho a cada execução.
- O refresh token deixa de valer se: o app OAuth está em modo "Testing" no Google Cloud (expira em 7 dias), você revogou o acesso, ficou 6 meses sem uso ou trocou a senha com escopos sensíveis. Sintoma: categoria `credencial` com `invalid_grant`.
- Renovar: publique o app OAuth ("In production"), refaça a autorização local, gere o JSON novo e atualize o secret `YOUTUBE_TOKEN_JSON` em Settings > Secrets. Não cole o token em issues, logs ou commits.
- Escopo: o código (`services/youtube_service.py`) não define escopos; usa os do JSON do token (`Credentials.from_authorized_user_info(info_token)` sem `scopes`). Para `videos.insert` o mínimo é `https://www.googleapis.com/auth/youtube.upload`. Confira que o token foi gerado só com esse escopo e não com `youtube` ou `youtube.force-ssl` (mais amplos).
