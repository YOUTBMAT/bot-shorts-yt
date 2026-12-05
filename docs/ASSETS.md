# Assets

## fundo.mp4 (Git LFS)
`.gitattributes` tem `*.mp4 filter=lfs diff=lfs merge=lfs -text`, então todo `.mp4` versionado vai para o LFS (hoje: `fundo.mp4`, ~218 MB). Depois de clonar rode `git lfs pull`. Sem isso o arquivo é só um ponteiro de texto e o bot falha com `❌ Vídeo de fundo 'fundo.mp4' corrompido ou ilegível`. Cuidado com a cota de armazenamento e banda do LFS no GitHub; cada checkout do CI baixa o arquivo.

## musica.mp3
Binário comum (~6 MB) versionado direto no git, sem LFS (`.gitattributes` só cobre `*.mp4`). Trocar o arquivo aumenta o histórico do repositório. Licença: veja `docs/MIDIA_LICENCAS.md`.

## assets/videos/ e assets/imagens/
O `media_service` (`LocalMediaProvider`) procura vídeos em `assets/videos/` (subpastas por tema) e imagens em `assets/imagens/`. **Essas pastas não existem no repositório.** Comportamento sem elas:
- Se a biblioteca local está vazia, o provider usa o arquivo legado `fundo.mp4` e imprime `ℹ️ Biblioteca de mídia local vazia em '...'; usando o arquivo legado 'fundo.mp4'.`
- Sem `PEXELS_API_KEY`, todo B-roll vem de `fundo.mp4`. Com a chave, o Pexels é o primário e `fundo.mp4` é o fallback.
- Sem `fundo.mp4` válido e sem Pexels: `❌ Nenhum vídeo de fundo disponível para montar os B-rolls.`
Para usar uma biblioteca própria, crie `assets/videos/` (e cuide de LFS para `.mp4`).

## Cache (cache/pexels)
- Fica em `cache/pexels` (com `metadata.json`) e está no `.gitignore`. Não é commitado.
- No CI, vai e volta por `actions/cache` (chave com SO, Python, hash do `requirements.txt` e `run_id`; restaura o mais recente). O GitHub apaga caches sem acesso por 7 dias e limita o total por repositório (10 GB por padrão).
- Retenção: entradas valem `CACHE_TTL_HOURS = 24` horas. Ao final de cada execução o bot chama `limpar_cache_temporario()`, que remove cache expirado e downloads `.part` interrompidos.
- O histórico de mídia usada (`media_history.json`, últimos 10 itens) é persistido por commit, não pelo cache.
