# Issue BOT-08: Automação e Runner Efêmero

## Descrição
Configurar o workflow do GitHub Actions para agendamento diário de publicação (18:00 UTC) e commit/push automático de estados e caches em runners efêmeros.

## Escopo Técnico
- **Workflow:** `.github/workflows/agendador.yml`.
- **Permissões de Escrita:** Configuração de permissões no repositório para persistir alterações em `media_history.json`, `estado_publicacao.json` e `cache/`.

## Critérios de Aceite
- [ ] Agendamento funcional diário via GitHub Actions.
- [ ] Persistência de estado entre execuções efêmeras via commit e push automático.
- [ ] Execução manual habilitada no workflow.
