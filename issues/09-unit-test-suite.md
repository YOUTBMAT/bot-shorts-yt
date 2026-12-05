# Issue BOT-09: Suíte de Testes e Mocks

## Descrição
Desenvolver e manter a suíte de testes unitários e de integração para validar o funcionamento dos serviços do bot com uso de mocks para APIs externas.

## Escopo Técnico
- **Testes:** Diretório `tests/` (ex: `tests/test_pexels_broll.py`).
- **Execução:** `python -m unittest discover -s tests -v`.
- **Mocks:** Isolação de chamadas externas (Pexels, YouTube, Gemini).

## Critérios de Aceite
- [ ] Coleta e execução bem-sucedida de todos os testes unitários.
- [ ] Isolamento de APIs externas com mocks adequados.
- [ ] Garantia de regressão a cada alteração no pipeline.
