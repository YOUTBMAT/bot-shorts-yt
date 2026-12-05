# Métricas

## O que é medido
A cada execução, o final de `bot_main.py` acumula um registro em `metricas.json` (escrita atômica, versão 1, últimas 200 execuções). Implementação: `services/metricas.py`, a partir do `run_summary.json`. Falha ao gravar métricas só imprime aviso e nunca derruba o bot.

Por execução: data (UTC), resultado (`sucesso`, `falha`, `dry-run`), `dry_run`, etapa e categoria da falha, duração total e por etapa, etapas concluídas e `fallback_midia`.

`fallback_midia` é `true` se alguma mídia usada veio da fonte local (`fundo.mp4` ou biblioteca) em vez do Pexels. É `null` quando não dá para saber (falha antes do render).

## Agregados
`services.metricas.agregados(dados, ultimas=14)` considera as últimas N execuções reais (dry-run fica de fora):
- taxa de sucesso geral e por etapa (etapas ok / etapas tentadas);
- tempo médio por etapa (só execuções em que a etapa terminou ok);
- taxa de fallback de mídia (só onde o valor é conhecido).

Exemplo: `python -c "import json; from services.metricas import agregados; print(agregados(json.load(open('metricas.json'))))"`.

## Persistência
O workflow persiste `metricas.json` no passo "Persistir estado de publicação", junto dos outros arquivos de estado, então as métricas acumulam entre execuções.

## Metas (proposta, não aprovadas)
- Sucesso de publicação >= 90% nos últimos 14 dias.
- Render (etapa Render) < 10 minutos em média.
- Fallback de mídia: acompanhar; meta a definir depois de ter dados.

## O que não dá para medir aqui
Retenção, visualizações e engajamento exigem a YouTube Analytics API (outro escopo OAuth e outro fluxo). Fora de escopo por enquanto.
