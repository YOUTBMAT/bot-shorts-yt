# Testes

Rodar tudo (a partir da raiz do repo):

    set PYTHONIOENCODING=utf-8
    .venv\Scripts\python -m unittest discover -s tests

Um arquivo: `.venv\Scripts\python -m unittest tests.test_legendas -v`

`_helpers.py`: stubs de dependencias pesadas (moviepy etc.), reconfigure de stdout/stderr e fakes compartilhados. Importe-o antes de `services`.

| Arquivo | Unidade |
|---|---|
| test_pexels_api.py | Queries visuais, busca/erros HTTP, User-Agent/Cloudflare, fallback de queries, diagnostico |
| test_pexels_cache.py | Cache de arquivos do Pexels e orcamento residual |
| test_media_manager.py | Fallback Pexels->Local, pool, historico/descarte, retry, pontuacao e escolha contextual de B-roll |
| test_legendas.py | Safe zone, animacao, hook zoom, texto do segmento, legenda ativa |
| test_video_composicao.py | Clip de fundo (loop/corte), geometria vertical 1080x1920, resize, fundo multiplo |
| demais test_*.py | Um por servico (bot_main, editorial, tts, script, estado, QA, render...) |
