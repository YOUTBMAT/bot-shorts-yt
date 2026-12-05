# Issue BOT-06: Validação Técnica Pré-upload

## Descrição
Garantir que o vídeo renderizado passe por rigorosa validação técnica antes de ser enviado ao YouTube, impedindo o upload de arquivos corrompidos, vazios ou fora do formato vertical.

## Escopo Técnico
- **Validação Técnica:** Verificação em `services/video_service.py` e `bot_main.py` checando:
  1. Existência do arquivo.
  2. Tamanho não vazio (bytes $> 0$).
  3. Resolução exata de **1080 × 1920**.
  4. Presença de faixa de áudio válida.
  5. Duração positiva.

## Critérios de Aceite
- [ ] Bloqueio automático de upload caso o vídeo falhe em qualquer critério técnico.
- [ ] Mensagens de log claras informando o resultado da validação técnica.
- [ ] Proteção contra publicação de arquivos corrompidos ou mal renderizados.
