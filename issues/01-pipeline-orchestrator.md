# Issue BOT-01: Orquestrador Principal do Pipeline

## Descrição
Desenvolver e manter o ponto de entrada e orquestração central do bot de Shorts em `bot_main.py`, coordenando a execução sequencial e segura de cada etapa do pipeline.

## Escopo Técnico
- **Orquestração:** `bot_main.py` chamando em ordem script, TTS, mídia, renderização, validação e upload.
- **Tratamento de Erros:** Captura de exceções e logging em cada etapa para evitar quebras silenciosas.

## Critérios de Aceite
- [ ] Execução fluida do pipeline completo via `python bot_main.py`.
- [ ] Tratamento adequado de erros e interrupções em qualquer estágio.
- [ ] Logs claros informando o progresso da geração e publicação.
