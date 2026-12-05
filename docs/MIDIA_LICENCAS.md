# Mídia: licenças, atribuição e retenção

## Pexels (B-roll)
- Licença: **Pexels License**, texto oficial em https://www.pexels.com/license/
- Resumo da licença (conferido na página oficial em 2026-12-05): fotos e vídeos podem ser usados de graça e modificados. Atribuição não é obrigatória, mas é bem-vinda. Não é permitido: mostrar pessoas identificáveis de forma ofensiva ou negativa; vender cópias sem modificação; sugerir endosso de pessoas ou marcas; redistribuir em outras plataformas de stock ou wallpaper; usar como marca ou nome comercial.
- Diretrizes da API (https://www.pexels.com/api/documentation/#guidelines, conferidas em 2026-12-05): ao usar a API, mostrar um link para o Pexels e creditar o autor quando possível (ex.: "Vídeo de Fulano no Pexels").
- Atribuição adotada (boa prática): cada mídia baixada guarda em `cache/pexels/metadata.json` (campo `fonte`): `id`, `url` da página, `autor`, `autor_url`, `licenca` ("Pexels License"). Ao publicar, a lista usada vai em `estado_publicacao.json` (campo `midias` do vídeo), se o chamador passar `midias=` para `fazer_upload_youtube`.
- Trechos sem B-roll relevante (candidato abaixo do limiar ou só query genérica) usam fundo neutro e ficam registrados em `fallbacks` (metadata do cache e `media_history.json`) com o motivo.

## Arquivos do repositório
| Arquivo | Origem | Licença |
|---|---|---|
| `musica.mp3` | **não verificada** (a confirmar pelo autor do repositório) | **não verificada** |
| `fundo.mp4` | **não verificada** (a confirmar pelo autor do repositório) | **não verificada** |

Enquanto a origem não for confirmada, não há garantia de direito de uso comercial/monetização no YouTube.

## Retenção do cache
- `cache/pexels/*.mp4`: expira em `CACHE_TTL_HOURS` (ver `services/media_service.py`); `limpar_cache_expirado()` remove arquivos expirados, órfãos e `.part`/`.tmp` ao fim de cada execução.
- `metadata.json`: entradas expiradas saem junto; `fallbacks` guarda os últimos 50 registros.
- `media_history.json`: últimas 10 mídias usadas (anti-repetição) e últimos 50 fallbacks.
- `estado_publicacao.json`: permanente (impede republicação); proveniência das mídias é mantida por vídeo.
- Esses três JSON têm campo `versao` (atual: 1); formato antigo sem versão é lido e migrado ao salvar. Arquivo corrompido gera erro; corrija ou remova manualmente.
