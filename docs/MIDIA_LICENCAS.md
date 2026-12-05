# Mídia: licenças, atribuição e retenção

## Pexels (B-roll)
- Licença: **Pexels License**, texto oficial em https://www.pexels.com/license/
- Resumo conforme a licença publicada (conferir o texto vigente): fotos e vídeos são gratuitos para uso comercial e não comercial, sem obrigação de atribuição (recomendada); é proibido vender o conteúdo sem modificação, redistribuí-lo como está em outro serviço de mídia e usar pessoas ou marcas identificáveis de forma que sugira endosso.
- NOTA DE VERIFICAÇÃO: o site retornou HTTP 403 ao acesso automatizado em 2026-12-05, então o resumo acima NÃO foi reconferido contra a página atual. O dono deve ler o texto vigente.
- Atribuição adotada (boa prática): cada mídia baixada guarda em `cache/pexels/metadata.json` (campo `fonte`): `id`, `url` da página, `autor`, `autor_url`, `licenca` ("Pexels License"). Ao publicar, a lista usada vai em `estado_publicacao.json` (campo `midias` do vídeo), se o chamador passar `midias=` para `fazer_upload_youtube`.
- Trechos sem B-roll relevante (candidato abaixo do limiar ou só query genérica) usam fundo neutro e ficam registrados em `fallbacks` (metadata do cache e `media_history.json`) com o motivo.

## Arquivos do repositório
| Arquivo | Origem | Licença |
|---|---|---|
| `musica.mp3` | a confirmar pelo dono | a confirmar pelo dono |
| `fundo.mp4` | a confirmar pelo dono | a confirmar pelo dono |

Enquanto a origem não for confirmada, não há garantia de direito de uso comercial/monetização no YouTube.

## Retenção do cache
- `cache/pexels/*.mp4`: expira em `CACHE_TTL_HOURS` (ver `services/media_service.py`); `limpar_cache_expirado()` remove arquivos expirados, órfãos e `.part`/`.tmp` ao fim de cada execução.
- `metadata.json`: entradas expiradas saem junto; `fallbacks` guarda os últimos 50 registros.
- `media_history.json`: últimas 10 mídias usadas (anti-repetição) e últimos 50 fallbacks.
- `estado_publicacao.json`: permanente (impede republicação); proveniência das mídias é mantida por vídeo.
- Esses três JSON têm campo `versao` (atual: 1); formato antigo sem versão é lido e migrado ao salvar. Arquivo corrompido gera erro; corrija ou remova manualmente.
