# Issue BOT-04: Seleção de Mídia e B-roll Pexels

## Descrição
Implementar o serviço de busca de mídias locais ou vídeos contextuais no Pexels (B-roll), com controle de cache, histórico de uso e fallback para mídias locais ou fundo genérico (`fundo.mp4`).

## Escopo Técnico
- **Media Service:** `services/media_service.py` e modelo em `models/media.py`.
- **Busca Pexels:** Consulta à API do Pexels para trechos da narração, com suporte a cache local de downloads.
- **Histórico:** `media_history.json` para rastrear mídias já utilizadas e evitar repetições excessivas.

## Critérios de Aceite
- [ ] Busca contextual de B-rolls no Pexels com fallback robusto para biblioteca local e `fundo.mp4`.
- [ ] Gerenciamento eficiente de cache de arquivos de vídeo baixados.
- [ ] Atualização e persistência correta de `media_history.json`.
