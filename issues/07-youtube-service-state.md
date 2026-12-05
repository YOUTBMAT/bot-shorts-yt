# Issue BOT-07: Serviço do YouTube e Persistência de Estado

## Descrição
Implementar a autenticação na YouTube Data API, publicação segura de vídeos e persistência de estado em `estado_publicacao.json` usando hash SHA-256 do roteiro.

## Escopo Técnico
- **YouTube Service:** `services/youtube_service.py`.
- **Persistência:** Registro em `estado_publicacao.json` do hash SHA-256 do roteiro, status (`PUBLICADO`) e ID retornado pela API.
- **Idempotência:** Verificação prévia para ignorar reprocessamento do mesmo roteiro.

## Critérios de Aceite
- [ ] Autenticação bem-sucedida via credenciais da YouTube Data API (`YOUTUBE_TOKEN_JSON`).
- [ ] Persistência atômica e verificação de estado para evitar duplicação de uploads.
- [ ] Tratamento de erros da API do YouTube.
