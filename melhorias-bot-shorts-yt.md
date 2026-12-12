# Melhorias para o `bot-shorts-yt`

Documento gerado em 2026-12-11 a partir da leitura do seu repositório e de cinco projetos de referência.

- Seu projeto: https://github.com/YOUTBMAT/bot-shorts-yt
- Referências: [SaarD00/AI-Youtube-Shorts-Generator](https://github.com/SaarD00/AI-Youtube-Shorts-Generator) (**SaarD00**), [aaurelions/short-video-maker](https://github.com/aaurelions/short-video-maker) (**aaurelions**), [szsupun/YoutubeAI](https://github.com/szsupun/YoutubeAI) (**szsupun**), [FujiwaraChoki/MoneyPrinter](https://github.com/FujiwaraChoki/MoneyPrinter) (**MoneyPrinter**), [gyoridavid/short-video-maker](https://github.com/gyoridavid/short-video-maker) (**gyori**, arquivado em 01/12/2026, mas ainda serve de referência).

---

## 0. Como ler este documento

### O que eu li (e o que não li)

Na elaboração original, não foi possível abrir o código de `services/`, o workflow `agendador.yml`, o `requirements.txt` nem os outros `docs/` (o GitHub bloqueou/limitou o acesso automatizado). Na revisão da Fase 0, esses arquivos foram inspecionados localmente; divergências abaixo foram corrigidas para refletir o código real.

- Cada item tem uma linha **Verificar** quando a funcionalidade pode já existir no seu código.
- Onde digo "ideia nova", a sugestão não vem dos repos de referência, é uma extrapolação minha a partir do que o seu pipeline já faz.
- Nas referências, só afirmo o que o README/árvore deles documenta. "n/d" = não documentado (pode existir no código).

### Legenda das tabelas

| Coluna | Significado |
|---|---|
| **Esf.** | Esforço: **P** (horas), **M** (1–2 dias), **G** (vários dias) |
| **Imp.** | Impacto esperado: **A**lto, **M**édio, **B**aixo |
| **Dep.** | Dependência nova? **Não** = só stdlib/ferramentas que você já usa. Qualquer "Sim" traz justificativa. Tabelas sem essa coluna (H, I, J, N, O) não introduzem dependência de runtime; ferramentas só de desenvolvimento vêm marcadas como dev-only. |
| **Origem** | De onde veio a ideia (repo de referência ou "ideia nova") |

### Restrições assumidas (confirme se ainda valem)

Montei as sugestões para **não** esbarrar nisto:

1. Não reordenar a cadeia de TTS existente nem introduzir `GOOGLE_APPLICATION_CREDENTIALS`. O código atual usa somente Edge TTS, com vozes de reserva do mesmo provedor; não há fallback multi-provedor. Se Google TTS for aprovado no futuro, use `GOOGLE_TTS_API_KEY`.
2. Não rebaixar do Python 3.14.
3. Não mexer no comportamento do fallback de HTTP 403 do Pexels nem no aviso de região preta do `fundo.mp4`.
4. Nenhuma dependência nova sem justificativa (por isso a coluna **Dep.**).

**Status do catálogo após inspeção/execução da Fase 0:** ✓ já existe · ~ parcial · — não existe. Os marcadores junto aos IDs representam o estado real do repositório, não aprovação para implementar.

---

## 1. Resumo executivo

Seu bot já tem algo que **nenhum** dos cinco repos de referência tem: estado idempotente por hash do roteiro (`PUBLICADO` / `EM_ANDAMENTO` / `FALHA`), QA audiovisual antes do upload, dry-run, métricas, alerta por issue e testes automatizados. Os repos de referência são mais fortes em **ritmo visual**, **estrutura do roteiro por cena**, **retomada por etapa**, **áudio** (mixagem/música por humor) e **ergonomia** (CLI, Docker, `.env.example`).

### As 12 melhorias de maior retorno

| # | Melhoria | Por quê | Origem | Esf. | Itens |
|---|---|---|---|---|---|
| 1 | Roteiro em **JSON por cena** com schema (hook, narração, 2 consultas visuais, humor, ênfase) | Destrava mídia, legenda e música guiadas por dados; elimina parse frágil | SaarD00, gyori, aaurelions | M | A1 |
| 2 | **Checkpoints por etapa** + `--resume` / regeneração granular | Hoje não há retry de render; checkpoints permitiriam retomar etapas sem repetir Gemini/TTS/Whisper | aaurelions | M–G | G1, G2 |
| 3 | **Cortes mais rápidos** (A/B split ou punch-in) a cada 2–3 s | Retenção em Shorts depende de ritmo visual | SaarD00 | M | C1, D3 |
| 4 | **Legendas karaokê** (palavra ativa destacada) + hook card | Legenda é o principal elemento visual de retenção | gyori | M | D1, D2 |
| 5 | **Mixagem de áudio**: ducking, loudnorm -14 LUFS, remoção de silêncio | Áudio inconsistente derruba retenção e passa vergonha em QA | SaarD00 (silêncio), gyori (volumes) | M | B2, E2, E3 |
| 6 | **Música por humor** com biblioteca indexada (licença + mood) | Variedade e coerência; reduz risco de licença | gyori, szsupun | M | E1 |
| 7 | **Agendamento** (`private` + `publishAt`) e modo "aprovar antes" | Desacopla geração do horário de publicação; permite revisão humana | SaarD00 (`upload_scheduled.py`) | P–M | F2, O6 |
| 8 | **Ciclo de feedback**: estatísticas pós-publicação alimentando o prompt | Seu `metricas.json` hoje mede execução, não desempenho | szsupun (dados do canal) | M | K1–K3, A6 |
| 9 | **Preflight `--check`** | `concurrency`, `timeout-minutes` e permissões mínimas já existem no workflow; falta validação antecipada | SaarD00 (`--check`) | P | H1, H2, H9 |
| 10 | **Dockerfile e LICENSE** | `.env.example` foi adicionado na Fase 0; Dockerfile não existe e LICENSE permanece pendente de decisão | SaarD00, gyori, MoneyPrinter | P | M1, M2, N6 |
| 11 | **Dedupe semântico** de roteiros e rotação de formatos | Evita repetição e reduz risco de política de conteúdo "inautêntico/em massa" | szsupun (`used_prompts.json`) | P–M | A4, A2, O1 |
| 12 | **Auto-reconciliação** de `EM_ANDAMENTO` | Hoje é manual (passos 1–4 do `OPERACAO.md`) | ideia nova | M | F5, H11 |

---

## 2. Matriz comparativa de funcionalidades

✅ = documentado · ❌ = documentado como ausente/limitação · n/d = não documentado no README

| Funcionalidade | **Seu bot** | SaarD00 | aaurelions | szsupun | MoneyPrinter | gyori |
|---|---|---|---|---|---|---|
| Roteiro por LLM | ✅ Gemini | ✅ Gemini | ✅ Gemini | ✅ Gemini | ✅ Ollama local | n/d (você passa o texto) |
| Roteiro estruturado por cena (JSON) | n/d | ✅ 8–9 cenas, `visual_1`/`visual_2` | ✅ `VideoPlan` | ✅ cenas com timestamps | n/d | ✅ `scenes[].text/searchTerms` |
| Estrutura narrativa fixa | n/d | ✅ Hook → Contexto → Mecanismo → Virada | n/d | ✅ formato 8 s em 4 cortes | n/d | n/d |
| TTS | ✅ edge-tts (único; vozes reserva do mesmo provedor) | ✅ edge-tts | ✅ Gemini TTS | n/d | n/d | ✅ Kokoro (só inglês) |
| Legendas sincronizadas | ✅ Whisper + Pillow | n/d | n/d (texto sobreposto) | n/d | n/d | ✅ Whisper.cpp + Remotion |
| Destaque da palavra ativa | n/d | n/d | n/d | n/d | n/d | ✅ `captionBackgroundColor` |
| B-roll Pexels | ✅ contextual + cache + histórico | ✅ 2 vídeos por cena | ❌ (gera imagem) | ❌ (gera vídeo Veo) | n/d | ✅ + termos "coringa" |
| Vídeo/imagem gerado por IA | ❌ | ❌ | ✅ imagem de fundo | ✅ Veo | n/d | ❌ |
| Transições entre cenas | n/d | ✅ `xfade` aleatório | n/d | n/d | n/d | n/d |
| Remoção de silêncio na voz | n/d | ✅ | n/d | n/d | n/d | n/d |
| Música | ✅ `musica.mp3` | n/d | ✅ gerada pelo Gemini | ✅ aleatória, 30% | n/d | ✅ por humor (12 tags) + 4 volumes |
| Mascote/avatar | ❌ | ✅ cena aleatória | n/d | ✅ | n/d | ❌ |
| Estado idempotente/anti-duplicação | ✅ hash SHA-256 | n/d | ✅ SQLite | ✅ `used_prompts.json` | ✅ fila em Postgres | n/d |
| Retomar de onde falhou | ❌ sem checkpoints/retry de render | n/d | ✅ `--resume` | n/d | ✅ fila reinicia | n/d |
| Regenerar só um asset | n/d | n/d | ✅ `--regenerate-*` | n/d | n/d | n/d |
| QA automática antes do upload | ✅ | n/d | n/d | n/d | n/d | n/d |
| Upload YouTube | ✅ | ✅ + título/desc/tags | ❌ (gera metadados) | ✅ | TikTok (cookie `sessionid`) | ❌ |
| Metadados traduzidos | n/d | n/d | ✅ idioma do público | n/d | n/d | n/d |
| CI agendado | ✅ Actions | ✅ Actions/cron | n/d | n/d | n/d | n/d |
| Dry-run / preflight | ✅ `--dry-run` | ✅ `--check` | n/d | n/d | n/d | n/d |
| CLI com várias flags | parcial | ✅ 9 flags | ✅ ~8 flags | n/d | n/d | n/d |
| Rotação de chaves de API | n/d | n/d | ✅ | n/d | n/d | n/d |
| Web UI | ❌ | ✅ Flask + senha | ❌ | ❌ | ✅ Frontend | ✅ (comunidade) |
| REST / MCP | ❌ | ❌ | ❌ | ❌ | API + worker | ✅ REST + MCP |
| Docker | ❌ (não aparece) | ✅ gunicorn, 1 worker | ❌ | ❌ | ✅ compose | ✅ 3 imagens |
| `.env.example` | ✅ (adicionado na Fase 0) | ✅ | ❌ | ❌ | ✅ | ✅ |
| Métricas de execução | ✅ `metricas.json` | ❌ | ❌ | ❌ | ❌ | ❌ |
| Testes automatizados | ✅ `unittest` | n/d | n/d | n/d | ✅ `tests/` | ✅ vitest |
| Documentação em `docs/` | ✅ | ❌ | ❌ | ❌ | ✅ | ❌ |

---

## 3. Catálogo de melhorias

### A. Roteiro e editorial (`services/script_service.py`, `services/editorial.py`)

#### A1. Saída estruturada por cena (schema JSON) [~]

**Oportunidade.** SaarD00 pede ao Gemini um JSON de 8–9 cenas com duas consultas visuais por cena; gyori trabalha com `scenes[{text, searchTerms}]`; aaurelions gera um `VideoPlan` completo. Se o seu `script_service` devolve texto corrido (ou JSON mínimo), hoje a mídia precisa *inferir* o que buscar (dicionário PT→EN + extração de palavras-chave).

**O que fazer.** Usar saída estruturada do Gemini (`response_mime_type="application/json"` + `response_schema`) e substituir o parse livre. Campos sugeridos (apêndice B1 tem o schema completo):

- `hook` (texto dos 3 primeiros segundos) e `hook_on_screen` (texto curto para exibir na tela)
- `scenes[]`: `narration`, `visual_queries_en[2]`, `visual_queries_pt` (opcional), `mood`, `duration_hint_s`, `emphasis_words[]`, `on_screen_text` (opcional)
- `title`, `description`, `hashtags[]`, `tags[]` na mesma chamada (ou em chamada irmã), já respeitando limites da API do YouTube
- `format` (listicle, mito vs. fato, "você sabia", mini-história, pergunta-resposta) para a rotação em A2

**Ganhos encadeados.** Consultas em inglês vindas do LLM viram a fonte primária para o Pexels (o dicionário PT→EN vira fallback); `mood` guia a música (E1); `emphasis_words` guia o destaque nas legendas (D1).

- **Onde:** `script_service.py`, `media_service.py`, `video_service.py`.
- **Critério de aceite:** roteiro inválido (campo ausente, cena vazia, soma de duração fora de 20–55 s) é rejeitado e reenviado com a mensagem de erro de validação; testes cobrindo schema válido, inválido e JSON truncado.
- **Verificar:** como o roteiro é dividido hoje em "trechos de ~6 s" (por tempo após a narração? por frase?). Com `duration_hint_s` por cena dá para alinhar B-roll e narração na origem.
- **Origem:** SaarD00, gyori, aaurelions · **Esf.** M · **Imp.** A · **Dep.** Não

#### A2. Estrutura narrativa fixa + rotação de formatos [~]

Adotar a espinha do SaarD00 (Hook → Contexto → Mecanismo → Virada) como padrão e **rotacionar** entre 4–6 formatos, registrando o último formato usado em `historico_roteiros.json` para não repetir o mesmo dois dias seguidos. Regras de prompt úteis: hook em até 3 s sem saudação, frases de até ~12 palavras, uma ideia por cena, fechamento que remete ao início (incentiva replay). Também ajuda a variar o conteúdo (ver O1).

- **Origem:** SaarD00 · **Esf.** P · **Imp.** M–A · **Dep.** Não

#### A3. Passe de seleção/autocrítica do hook [—]

Gerar 5 hooks candidatos, pedir ao modelo uma nota 1–10 por critérios (curiosidade, clareza, promessa, ≤ 3 s falados) e escolher o melhor. Uma chamada extra por vídeo, barata e com grande efeito em retenção inicial.

- **Origem:** ideia nova (inspirada no `planner` do aaurelions) · **Esf.** P · **Imp.** M · **Dep.** Não

#### A4. Dedupe semântico além do hash [~]

O hash SHA-256 só detecta roteiro **idêntico**. Acrescentar:

1. **Lista de temas recentes no prompt** ("não repita: …"), como szsupun faz com `used_prompts.json`; injetar os últimos 30 temas normalizados.
2. O código já rejeita similaridade por Jaccard de palavras com limiar 0,6. Não substituir esse critério nem mudar o limiar sem medir o impacto nos dados de `historico_roteiros.json`; um critério complementar só deve ser considerado se agregar valor sem alterar esse comportamento.

Stdlib apenas (`unicodedata`, `re`, conjuntos).

- **Origem:** szsupun · **Esf.** P · **Imp.** M–A · **Dep.** Não

#### A5. Banco/buffer de roteiros [—]

Gerar lote (ex.: 7 roteiros) em uma execução, validar e guardar com status `PENDENTE`/`USADO`; a publicação diária só consome o buffer. Benefícios: tolera indisponibilidade do Gemini, usa melhor a cota (menos tentativas no horário nobre), permite revisão humana. É a versão leve da fila com worker do MoneyPrinter (que exige API + worker + Postgres, pesado demais para Actions).

- **Verificar:** como `historico_roteiros.json` modela entradas hoje; um campo `status` e `lote_id` costuma bastar.
- **Origem:** MoneyPrinter (conceito) · **Esf.** M · **Imp.** M · **Dep.** Não

#### A6. Temas a partir de dados do canal [—]

szsupun pede à IA ideias com base nos dados do canal. Versão realista para você: depois de K1/K2, resumir em linhas curtas "temas/formatos com melhor retenção nos últimos 30 dias" e injetar no prompt de geração de ideias (com limite de tokens e sem sobrescrever as regras editoriais).

- **Origem:** szsupun · **Esf.** M · **Imp.** A (a longo prazo) · **Dep.** Não

#### A7. Calendário editorial / séries [—]

Arquivo `config/series.yaml` (ou `.json`, sem dependência de PyYAML) mapeando dia da semana → série/formato/voz/humor musical. Dá identidade ao canal e simplifica A2 e K3.

- **Origem:** ideia nova · **Esf.** P · **Imp.** M · **Dep.** Não (use JSON; YAML exigiria PyYAML)

#### A8. Rotação de chaves e circuit breaker de modelos [~]

Você já tem `GEMINI_MODELS`. aaurelions mantém um *pool* de chaves (`GOOGLE_API_KEYS="k1,k2"`) e troca ao bater rate limit. Acrescente: `GEMINI_API_KEYS` (lista), *cool-down* por chave/modelo após 429 (ex.: 60 s → 5 min), e registro em `run_summary.json` de qual chave/modelo atendeu. Cuidado: use chaves **suas**, respeitando os termos de uso do Google AI Studio.

- **Origem:** aaurelions (`api_manager.py`) · **Esf.** P–M · **Imp.** M · **Dep.** Não

#### A9. Interface de provedor de LLM [—]

Abstrair `ScriptProvider` (Gemini padrão). MoneyPrinter usa Ollama local; **no GitHub Actions não há Ollama**, então isso só vale para desenvolvimento local/offline. Se for fazer, via HTTP em `localhost:11434` (sem SDK novo).

- **Origem:** MoneyPrinter · **Esf.** M · **Imp.** B (Actions) / M (local) · **Dep.** Não

#### A10. Revisão factual e de segurança do roteiro [~]

Segundo passo curto que marca afirmações numéricas, médicas, jurídicas ou políticas e devolve `risco: baixo|médio|alto`; reprovar ou reescrever em risco alto. Mais lista de bloqueio de termos para o seu nicho.

- **Origem:** ideia nova · **Esf.** P–M · **Imp.** M · **Dep.** Não

#### A11. Multi-idioma e localizações [—]

aaurelions gera título/descrição/hashtags no idioma do público. Para o YouTube, o campo `localizations` em `videos.update` permite título/descrição em outros idiomas no mesmo vídeo (verifique limites na referência da API) e `defaultLanguage`/`defaultAudioLanguage` melhoram a classificação.

- **Origem:** aaurelions · **Esf.** P · **Imp.** B–M · **Dep.** Não

---

### B. Voz (`services/tts_service.py`)

> Todos os itens abaixo são **aditivos**: não alteram a ordem de provedores existente.

| ID | Melhoria | Detalhe | Origem | Esf. | Imp. | Dep. |
|---|---|---|---|---|---|---|
| B1 [~] | **Voz por perfil/série** | Hoje `TTS_VOICE` é global. Permitir voz por série (A7) e `--voice` na CLI. Voz estável por série ajuda a identidade do canal; aaurelions tem `TTS_RANDOM_VOICE` para o caso contrário. | SaarD00, aaurelions | P | M | Não |
| B2 [—] | **Remoção de silêncio e respiros longos** | Pós-processar o áudio da voz com `silenceremove` (apêndice B2) **antes** da transcrição, para as legendas já nascerem alinhadas ao áudio final. | SaarD00 | P | M–A | Não |
| B3 [—] | **TTS por cena + cache** | Sintetizar por cena, com cache por `hash(texto, voz, rate, pitch)`. Dá duração exata por cena (SaarD00 lê durações por arquivo), reaproveita em retries e permite regenerar só uma cena (G2). | SaarD00, aaurelions | M | A | Não |
| B4 [—] | **Prosódia por trecho** | `edge-tts` aceita `rate`, `pitch` e `volume`; hook ligeiramente mais rápido, virada com pausa curta. | ideia nova | P | B–M | Não |
| B5 [—] | **Dicionário de pronúncia pt-BR** | Pré-processar números, siglas, moedas ("R$ 1,5 mi"), porcentagens e estrangeirismos antes do TTS. Reduz leituras erradas. | ideia nova | P | M | Não |
| B6 [—] | **Timestamps de palavra do próprio TTS como plano B** | Se o `edge-tts` da sua versão expõe *word boundaries*, use-os quando o `faster-whisper` falhar ou estourar tempo (verifique a API da versão instalada). | ideia nova | M | B–M | Não |
| B7 [—] | **Kokoro local — não adotar** | gyori documenta que o `kokoro-js` só suporta inglês. Não serve para PT-BR sem teste próprio. | gyori | — | — | — |

---

### C. Mídia / B-roll (`services/media_service.py`)

#### C1. Cortes mais rápidos (A/B split ou punch-in) [~]

**Problema.** Um B-roll por ~6 s de narração é lento para Shorts. SaarD00 corta cada cena **ao meio**, trocando o visual no meio da frase.

**Opção 1 (A/B split).** Dividir cada trecho em 2 sub-trechos de ~3 s com consultas diferentes (`visual_queries_en[0]` e `[1]`, vindas de A1). Custo: mais downloads, que disputam o orçamento `PEXELS_MAX_DOWNLOADS`.

**Opção 2 (sem custo de download, recomendada para começar).** Manter 1 clipe por trecho, mas alternar **enquadramento** a cada 2–3 s: zoom lento (Ken Burns 100% → 112%), *punch-in* (110%) e leve deslocamento horizontal. Cria percepção de ritmo sem baixar nada novo.

**Opção 3 (híbrida).** A/B split só nos trechos com duração > 5 s e quando houver orçamento residual de download.

- **Verificar:** a regra de orçamento lazy (conteúdo contextual antes do pool de reserva) deve continuar valendo; o A/B split precisa respeitar o mesmo orçamento residual.
- **Critério de aceite:** nenhum plano visual dura mais que 3,5 s; mudança de enquadramento ou de clipe em cada fronteira.
- **Origem:** SaarD00 · **Esf.** M · **Imp.** A · **Dep.** Não

| ID | Melhoria | Detalhe | Origem | Esf. | Imp. | Dep. |
|---|---|---|---|---|---|---|
| C2 [~] | **Consultas em inglês vindas do LLM + "termos coringa" por nicho** | Com A1, o LLM entrega `visual_queries_en`; o dicionário PT→EN vira fallback. gyori usa termos coringa fixos (`nature`, `globe`, `space`, `ocean`) quando não acha nada; troque por uma lista **por nicho/série**. | gyori | P | M | Não |
| C3 [~] | **Novo `MediaProvider` (ex.: Pixabay)** | A interface abstrata já existe. Provedor extra de vídeos gratuitos reduz "sem resultado". Inserir **somente** no caso "zero resultados adequados", sem tocar no tratamento do HTTP 403 do Pexels. Verifique a licença do provedor e registre em `docs/MIDIA_LICENCAS.md`. | ideia nova (gyori/SaarD00 só usam Pexels) | M | M | Não (HTTP via `requests`/o que você já usa) |
| C4 [~] | **Pré-normalização e cache de clipes** | Ao baixar, converter uma vez para 1080×1920, 30 fps, `yuv420p` (corte centralizado) e guardar no cache. O render deixa de reescalar a cada execução. A flag `yuv420p` + `faststart` também é a lição do SaarD00 contra arquivos corrompidos em alguns players. | SaarD00 | M | M | Não |
| C5 [~] | **Score de clipe com brilho/movimento** | Na tabela de scores já existente, somar penalidade para clipes muito escuros ou estáticos (amostrar 3 frames com Pillow ou usar `signalstats` do ffmpeg). **Não altera** o aviso de região preta do `fundo.mp4`. | ideia nova | M | M | Não |
| C6 [✓] | **Teto de downloads por trecho** | Já existe: no máximo 2 downloads por trecho e 15 por execução. Manter esses limites; não alterar sem nova decisão. | ideia nova | P | M | Não |
| C7 [—] | **Downloads em paralelo com limite** | `ThreadPoolExecutor(max_workers=3)` para baixar candidatos; I/O-bound, ganho direto de tempo. Respeite rate limit do Pexels (valores padrão públicos: ~200 req/h e 20 mil/mês — confirme no seu painel). | ideia nova | P | M | Não |
| C8 [✓] | **Registro de licença/autor por clipe** | Gravar em `media_history.json`: id, URL da página, autor, provedor. Gera `MIDIA_LICENCAS.md` e permite créditos opcionais na descrição. | ideia nova | P | B–M | Não |
| C9 [—] | **Mascote/avatar opcional** | SaarD00 injeta um vídeo de mascote em uma cena do meio; szsupun usa mascote recorrente. Versão leve: PNG/WebM com alpha no canto inferior, por 2–3 s em 1–2 pontos. Ajuda identidade de canal. | SaarD00, szsupun | M | B–M | Não |
| C10 [—] | **Tier opcional: imagem de fundo por IA + Ken Burns** | aaurelions gera a imagem de fundo com Gemini. Como tier **opt-in** (flag, padrão desligado) entre "sem resultado" e `fundo.mp4`; nunca no caminho do 403. Atenção a cota e custo. | aaurelions | M | B | Não (mesmo SDK Gemini) |

---

### D. Render, legendas e identidade visual (`services/video_service.py`)

#### D1. Legendas estilo karaokê [~]

gyori destaca o **item ativo** da legenda com cor de fundo configurável (`captionBackgroundColor`) e permite posição `top`/`center`/`bottom`. No seu pipeline (Pillow + timestamps do Whisper):

- Agrupar 2–4 palavras por tela; palavra falada em destaque (caixa arredondada ou cor).
- Palavras de `emphasis_words` (A1) em cor secundária.
- Contorno/sombra para contraste sobre B-roll claro.
- Opção de caixa-alta e de limite de largura (nunca ultrapassar a área segura já implementada).
- Cache de glifos/imagens de legenda por texto+estilo para acelerar o render.

- **Verificar:** como o código gera os frames de legenda hoje (um `ImageClip` por frase? por palavra?). Se for por frase, o karaokê pede um clipe por *janela de palavras*.
- **Critério de aceite:** teste de "golden frame" (I2) para 3 situações (frase curta, frase longa, palavra de ênfase).
- **Origem:** gyori · **Esf.** M · **Imp.** A · **Dep.** Não

| ID | Melhoria | Detalhe | Origem | Esf. | Imp. | Dep. |
|---|---|---|---|---|---|---|
| D2 [~] | **Hook card** | Texto grande (`hook_on_screen`) nos primeiros 1,5–2 s, com entrada animada, em cima do primeiro B-roll. | ideia nova | P | M–A | Não |
| D3 [~] | **Transições curtas** | SaarD00 sorteia `xfade` (fade/slide/wipe). Use 0,2–0,3 s, 3–4 tipos escolhidos por seed do hash do roteiro (determinístico, reprodutível). Em MoviePy, `crossfadein` ou composição com máscara; se o render ficar lento, concatene com `xfade` do ffmpeg. | SaarD00 | M | M | Não |
| D4 [~] | **Cauda (`paddingBack`) e final com loop** | gyori tem `paddingBack` (milissegundos após a narração). Acrescente 0,6–1,2 s de cauda e um final que "emenda" com o início (último frame com enquadramento do primeiro) para estimular replay. | gyori | P | M | Não |
| D5 [~] | **Escurecimento dinâmico para legibilidade** | aaurelions usa `BACKGROUND_DARKEN_OPACITY`. Em vez de escurecer tudo, aplicar gradiente apenas atrás da região de legenda. | aaurelions | P | M | Não |
| D6 [✓] | **Barra de progresso fina** | Linha de 4–6 px no topo/base mostrando o avanço do vídeo; reforço de retenção percebida. | ideia nova | P | B–M | Não |
| D7 [~] | **Parâmetros de encode explícitos** | `-pix_fmt yuv420p -movflags +faststart` (lição do SaarD00), `-preset veryfast -crf 21` como padrão do Actions; deixe `-preset slow` para renders locais. Verifique o que o `write_videofile` já recebe. | SaarD00 | P | M | Não |
| D8 [~] | **Config central de estilo** | aaurelions concentra tudo em `agent/config.py` (fontes, volumes, tempos). Crie `services/config.py` (dataclass) lendo env com valores padrão: fontes, tamanhos, cores, margens, volumes, durações. Facilita D1/D5 e testes. | aaurelions | M | M | Não |
| D9 [—] | **Perfis visuais por canal/série** | Um "tema" (cores, fonte, posição da legenda, mascote) selecionado por série (A7). | ideia nova | M | B–M | Não |
| D10 [—] | **Remotion — não adotar** | gyori usa Remotion (Node + Chromium, ≥ 3 GB de RAM por imagem Docker) e a licença do Remotion tem condições próprias. Trocaria toda a stack Python por outra; não compensa. | gyori | — | — | — |

---

### E. Áudio e música

| ID | Melhoria | Detalhe | Origem | Esf. | Imp. | Dep. |
|---|---|---|---|---|---|---|
| E1 [—] | **Biblioteca de músicas indexada** | `assets/music/index.json` com `arquivo`, `mood`, `bpm`, `duração`, `licença`, `fonte`. Seleção por `mood` do roteiro (A1) usando o vocabulário do gyori (`sad`, `melancholic`, `happy`, `euphoric/high`, `excited`, `chill`, `uneasy`, `angry`, `dark`, `hopeful`, `contemplative`, `funny/quirky`), sem repetir as últimas N faixas (histórico, como já faz com mídia). szsupun sorteia entre `.mp3` locais. **Só inclua faixas com licença clara** (YouTube Audio Library, Pixabay Music etc.), anotando no índice. | gyori, szsupun | M | A | Não |
| E2 [~] | **Ducking (música baixa sob a voz)** | `sidechaincompress` do ffmpeg (apêndice B2). Níveis nomeados `low/medium/high/muted` (gyori `musicVolume`) em vez de um número solto; szsupun usa 30% fixo. | gyori | P–M | A | Não |
| E3 [~] | **Loudness normalizado (-14 LUFS)** | `loudnorm=I=-14:TP=-1.5:LRA=11` na saída final; incluir checagem no QA (I1). | ideia nova | P | M–A | Não |
| E4 [~] | **Fade, trim e ponto de início aleatório** | Música mais longa que o vídeo: começar em offset aleatório (respeitando o `mood`), fade-in 0,5 s e fade-out 1 s. | ideia nova | P | B–M | Não |
| E5 [—] | **SFX leves** | *Whoosh* em transições e *pop* no hook, com volume muito baixo. Mesma regra de licença de E1. | ideia nova | M | B | Não |

---

### F. Metadados e upload (`services/youtube_service.py`)

#### F1. Metadados por schema, com limites validados [~]

szsupun mostra uma armadilha: o prompt manda "sem apóstrofos" e "exatamente 40 palavras-chave" para contornar JSON quebrado. Com saída estruturada (A1) isso some. Valide **antes** do upload: título ≤ 100 caracteres, descrição ≤ 5000 bytes, soma das tags ≤ 500 caracteres. Hashtags: poucas e relevantes (3–5) funcionam melhor que 15+; trate a regra do szsupun (15+ hashtags, 40 keywords) como referência de *formato*, não de *quantidade*.

- **Origem:** szsupun · **Esf.** P · **Imp.** M · **Dep.** Não

#### F2. Agendamento com `publishAt` [—]

SaarD00 tem `upload_scheduled.py`. Enviar com `privacyStatus="private"` + `publishAt` (UTC, ISO 8601) permite:

- gerar o vídeo a qualquer hora e publicar no horário nobre do seu público, sem depender do jitter do cron do Actions;
- distribuir até ~6 uploads/dia dentro da cota padrão (SaarD00: 1600 unidades por upload, 10.000 por dia);
- o modo "aprovar antes" (O6).

Corpo mínimo no apêndice B3.

- **Origem:** SaarD00 · **Esf.** P–M · **Imp.** A · **Dep.** Não

#### F5. Auto-reconciliação de `EM_ANDAMENTO` [~]

Hoje o `OPERACAO.md` pede para conferir o canal no Studio e editar o JSON. Automatize:

1. Incluir na descrição um marcador estável, p. ex. `ref:<hash12>` (ou `tags`), ao fazer o upload.
2. Ao encontrar `EM_ANDAMENTO`, listar os últimos uploads do canal e procurar o marcador. Achou → `PUBLICADO` + `video_id`. Não achou depois de uma janela de segurança (ex.: 2 h) → liberar para nova tentativa.

**Trade-off de escopo.** Listar uploads exige escopo de leitura (`youtube.readonly`) além de `youtube.upload`, o que contraria sua recomendação de escopo mínimo. Decisão sua: (a) manter o fluxo manual; (b) ampliar o escopo só para reconciliar; (c) usar um segundo token (somente leitura) apenas no job de reconciliação (H11).

- **Origem:** ideia nova · **Esf.** M · **Imp.** M–A · **Dep.** Não

| ID | Melhoria | Detalhe | Origem | Esf. | Imp. | Dep. |
|---|---|---|---|---|---|---|
| F3 [~] | **Campos extras do vídeo** | `categoryId` (ajuste ao nicho), `defaultLanguage`/`defaultAudioLanguage` (`pt-BR`), `selfDeclaredMadeForKids=false`, e o campo de divulgação de conteúdo sintético/alterado (confira o nome e a obrigatoriedade na referência da API e na política vigente). | szsupun (categoria), ideia nova | P | M | Não |
| F4 [—] | **Privacidade segura por padrão em contextos novos** | SaarD00 usa `private` por padrão e avisa: projeto Google Cloud **não verificado** tem uploads forçados a privado pelo YouTube. Documente isso em `SETUP.md` e deixe `--privacy` na CLI. | SaarD00 | P | B | Não |
| F6 [—] | **Primeiro comentário e playlist por série** | Exigem escopos mais amplos (`youtube` ou `youtube.force-ssl`). Só vale se você aceitar abrir mão do escopo mínimo; caso contrário, **não faça**. | ideia nova | M | B–M | Não |
| F7 [—] | **Contador de cota de API** | Registrar chamadas Pexels/Gemini e o uso de cota do YouTube em `run_summary.json`; alertar antes do limite diário. Consulte os valores vigentes em `docs/SETUP.md`, sem assumir custo fixo antigo por upload. | SaarD00 (nota de cota) | P | M | Não |
| F8 [~] | **Upload resumable com backoff e classificação** | O upload já usa protocolo *resumable* (`chunksize=-1`); ainda faltam retry/backoff e classificação específica de `quotaExceeded`, limite diário e 5xx. Preserve a semântica de `EM_ANDAMENTO` para timeout. | ideia nova | M | M | Não |
| F9 [—] | **Multi-canal** | Secrets `YOUTUBE_TOKEN_JSON_<PERFIL>` e perfil escolhido por série (A7). | ideia nova | M | B–M | Não |
| F10 [—] | **Publicação multi-plataforma** | MoneyPrinter sobe para TikTok usando o cookie `sessionid`, que é frágil e pode violar termos da plataforma — **não copie**. Se quiser TikTok/Instagram, use as APIs oficiais (exigem contas/aprovações) ou um serviço de agendamento. | MoneyPrinter | G | B–M | Depende |

---

### G. Estado, arquitetura e retomada

#### G1. Checkpoints por etapa (`runs/<run_id>/`) [—]

Cada execução ganha um diretório com um `manifest.json` e os artefatos de cada etapa:

```
runs/20261211T180000Z_ab12cd34ef56/
├── manifest.json      # run_id, hash do roteiro, etapas {status, início, fim, hash_saída}
├── roteiro.json
├── voz/               # cena_01.wav … + voz_final.wav
├── transcricao.json   # palavras + timestamps
├── midia/             # clipes escolhidos e normalizados
├── legendas/          # (opcional) frames/cache
├── video_final.mp4
└── metadata.json      # título, descrição, tags
```

O orquestrador (`bot_main.py`) passa a ser uma lista de estágios com contrato `entrada → saída → hash`. Hoje o render é chamado uma única vez: não existem 3 retries de render. Com checkpoints, uma retomada explícita evitaria repetir Gemini, TTS e Whisper após falha em uma etapa posterior. aaurelions mostra o valor disso (`--resume`).

- **Verificado:** não há retry de render no código atual.
- **Critério de aceite:** `python bot_main.py --resume <run_id>` retoma da primeira etapa não concluída; teste com falha injetada em render.
- **Origem:** aaurelions · **Esf.** M–G · **Imp.** A · **Dep.** Não

| ID | Melhoria | Detalhe | Origem | Esf. | Imp. | Dep. |
|---|---|---|---|---|---|---|
| G2 [—] | **Regeneração granular** | Flags `--regenerate-voice`, `--regenerate-media`, `--regenerate-captions`, `--regenerate-video` operando sobre um `run_id` (depende de G1). aaurelions tem `-rv`, `-rb`, `-rm`, `-rw`, `-rw0…`. Em `--dry-run` serve para iterar o visual sem custo. | aaurelions | M | M–A | Não |
| G3 [✓] | **Escrita atômica e versionada dos JSONs** | Os JSONs de estado/histórico/métricas usam arquivo temporário + `os.replace`, validação e versão (`versao`); históricos têm poda. Escritas agora preservam a versão JSON válida anterior em `.bak`. | ideia nova | P | A | Não |
| G4 [—] | **Branch dedicada ao estado** | O job `publicar` faz commit dos 4 JSONs em `main` a cada execução (ruído no histórico e risco de conflito de push). Alternativa: branch órfã `bot-state` só com esses arquivos; o workflow faz checkout dela. Compare com a opção SQLite do aaurelions: um `.sqlite` binário no git é pior para diff/merge; se quiser SQLite, use `actions/cache` ou *release asset*. | aaurelions (SQLite), ideia nova | M | M | Não (`sqlite3` é stdlib) |
| G5 [—] | **Reorganizar a raiz** | `state/` (JSONs de estado), `assets/` (`fundo.mp4`, `musica.mp3`, `music/`), `config/`. Adicionar `.codegraph/` ao `.gitignore` se for artefato de ferramenta. Mantenha caminhos configuráveis por env para não quebrar o workflow. | SaarD00 (`assets/`) | M | B–M | Não |
| G6 [~] | **Log estruturado com `run_id`** | `logging` da stdlib com formatter JSON-lines (campos: `run_id`, `etapa`, `nivel`, `duracao_ms`), mais saída legível no console. aaurelions usa `rich` + log em banco; `rich` seria dependência nova só por estética, **não justificada**. | aaurelions | P | M | Não |
| G7 [~] | **Interfaces explícitas** | `ScriptProvider`, `TTSProvider`, `MediaProvider` (já existe), `Renderer`, `Publisher`. Facilita testes com dublês, dry-run e G1. | ideia nova | M | M | Não |
| G8 [—] | **Fila com worker (estilo MoneyPrinter)** | Só faz sentido se você migrar para servidor próprio. Em Actions, A5 + `concurrency` (H1) entregam o benefício principal. | MoneyPrinter | G | B | Sim (Postgres) — não recomendado agora |

---

### H. CI/CD e operação (`.github/workflows/agendador.yml`)

| ID | Melhoria | Detalhe | Origem | Esf. | Imp. |
|---|---|---|---|---|---|
| H1 [✓] | **`concurrency`** | Já existe no workflow: grupo `publicar-shorts`, `cancel-in-progress: false`. | ideia nova | P | A |
| H2 [✓] | **`timeout-minutes` e `permissions` mínimos** | Já existem: timeouts por job/etapa e permissões mínimas separadas (`contents: read/write`, `issues: write`). | ideia nova | P | M–A |
| H3 [✓] | **Actions fixadas por SHA + Dependabot** | Já existe: Actions fixadas por SHA e Dependabot semanal para `github-actions` e `pip`. A situação de PRs abertos muda com o tempo; confira no GitHub. | ideia nova | P | M |
| H4 [✓] | **Cache de modelo Whisper e de pip** | Já existe cache de pip, do modelo Whisper e do Pexels no workflow. | ideia nova | P | M |
| H5 [~] | **Banda do Git LFS** | `fundo.mp4` está em LFS; `musica.mp3` é arquivo comum do Git (`docs/ASSETS.md`). O workflow já faz cache dos objetos LFS; uso mensal só pode ser verificado em Settings → Billing. | ideia nova | P | M–A |
| H6 [—] | **Inputs extras no `workflow_dispatch`** | `topic` (tema fixo), `runs` (quantidade), `privacy`, `publish_at`, `stage` (rodar só até X). Espelha as flags do SaarD00 (`--topic`, `--runs`, `--privacy`). | SaarD00 | P | M |
| H7 [—] | **`repository_dispatch`** | Permite disparar o workflow de fora (n8n, script, celular) com payload `{topic, privacy}`. É a alternativa leve ao REST/MCP do gyori, sem servidor. | gyori | P | B–M |
| H8 [✓] | **Notificação de sucesso e falha** | Webhook opcional `SHORTS_WEBHOOK_URL` com payload JSON compatível com Discord; informa título, link do vídeo ou etapa/categoria de falha e duração. Não envia durante `--dry-run`; falhas de webhook só geram aviso. | ideia nova | P | M |
| H9 [~] | **Preflight `--check`** | Implementado: valida FFmpeg/ffprobe, chave Gemini, token OAuth/refresh e escopo mínimo, vídeo de fallback e disco antes da geração. Cota restante não é exposta pela API com o escopo mínimo; confira no Google Cloud Console. | SaarD00 | M | A |
| H10 [~] | **Artefato do vídeo em falha** | SaarD00 mantém o MP4 mesmo quando o upload falha. Garanta `if: always()` no upload do artifact `run-summary` com o `video_final.mp4` (retenção curta para não estourar armazenamento). | SaarD00 | P | M |
| H11 [—] | **Job de reconciliação manual** | `workflow_dispatch` com `hash` e `acao` (`marcar_publicado:<id>` / `liberar`) que edita o estado e faz commit; automatiza os passos 2–4 do `OPERACAO.md` sem mexer em JSON na mão. Complementa F5. | ideia nova | P–M | M |
| H12 [—] | **Agendador resiliente** | Crons do Actions podem atrasar ou ser descartados. Com o estado idempotente, você pode agendar 2 gatilhos por dia (ex.: 18:00 e 21:00 UTC); o segundo só age se não houve publicação. Verifique também a regra do GitHub de desabilitar workflows agendados em repositórios públicos após 60 dias sem atividade (seus commits de estado provavelmente contam como atividade — confirme). | ideia nova | P | M |

---

### I. Qualidade, testes e QA

| ID | Melhoria | Detalhe | Esf. | Imp. |
|---|---|---|---|---|
| I1 [~] | **Ampliar o QA audiovisual** | Além de resolução/áudio/duração/legendas: (a) *loudness* alvo (E3); (b) `blackdetect` e `freezedetect` do ffmpeg para o vídeo final (apêndice B2) — complementam, sem substituir, o aviso de região preta já existente; (c) silêncio inicial > 0,5 s; (d) cobertura de legenda ≥ 95% da fala; (e) estouro de legenda fora da área segura; (f) duração-alvo (ex.: 20–55 s) e *hook* falado antes de 1,5 s. | M | A |
| I2 [—] | **Testes de "golden frame" para legendas** | Renderizar um frame de legenda com texto fixo e comparar com imagem de referência (diferença média de pixels com Pillow). Protege D1/D5 de regressões visuais. | M | M |
| I3 [~] | **Testes de contrato com fixtures gravadas** | Você já cobre 7 cenários do Pexels. Replicar o padrão para Gemini (JSON truncado, 429, resposta fora do schema), TTS (timeout, áudio vazio) e YouTube (`quotaExceeded`, `invalid_grant`, 5xx), com respostas gravadas em `tests/fixtures/`. | M | A |
| I4 [~] | **Smoke test de ponta a ponta no CI** | Em PR, rodar `--dry-run` com provedores falsos e `fundo.mp4` para validar o encadeamento e o render curto (5 s). O job `testes` hoje só roda `unittest`. | M | M |
| I5 [—] | **Cobertura e lint (somente desenvolvimento)** | `coverage.py` com limite mínimo e `ruff` (lint+format). São dependências de **dev** (fora de `requirements.txt`, num `requirements-dev.txt`), justificadas por pegar erros antes de gastar cota. `unittest` pode continuar; `pytest` não é necessário. | P | B–M |
| I6 [~] | **Schema do `run_summary.json`** | Teste que valida os campos e a redação de segredos (`[REDIGIDO]`). | P | M |

---

### J. Segurança

| ID | Melhoria | Detalhe | Esf. | Imp. |
|---|---|---|---|---|
| J1 [✓] | **Redação de `key=` em URLs e logs** | O redator de erros de upload mascara query parameters `key=`, valores de `Authorization` e mensagens de exceção (inclusive `requests`); teste usa URL fictícia. | P | A |
| J2 [—] | **Verificação de escopo do token na partida** | Consultar as informações do token (endpoint `tokeninfo` do Google) e falhar cedo se o escopo não for exatamente `youtube.upload`. Automatiza a recomendação do `OPERACAO.md`. | P | M |
| J3 [~] | **Secret scanning e push protection** | Ativar no repositório (Settings → Code security) e, localmente, `gitleaks` via pre-commit. | P | M |
| J4 [✓] | **Auditoria de dependências** | `pip-audit` no job `testes` (dev-only) e Dependabot (H3). Você já tem `constraints.txt`; considere hashes (`--require-hashes`) se quiser reprodutibilidade máxima. | P | M |
| J5 [—] | **`SECURITY.md` e `LICENSE`** | SaarD00 tem `SECURITY.MD`, `LICENSE` (MIT), `CONTRIBUTING.MD`, `CODE_OF_CONDUCT.MD`. Sem `LICENSE`, ninguém pode legalmente reutilizar seu código — escolha uma licença de propósito. | P | B–M |
| J6 [✓] | **Regras para PRs de forks** | Nunca usar `pull_request_target` com checkout de código do PR; garantir que PRs de forks rodem sem secrets. | P | M |
| J7 [✓] | **Rotação de segredos documentada** | Lista de secrets (nome, onde se obtém, validade, como rotacionar) em `docs/SETUP.md`. | P | B–M |

---

### K. Métricas, experimentos e feedback

Hoje `metricas.json` guarda métricas **da execução** (docs/METRICAS.md propõe metas). O que falta é medir **o desempenho dos vídeos** e fechar o ciclo.

| ID | Melhoria | Detalhe | Origem | Esf. | Imp. | Dep. |
|---|---|---|---|---|---|---|
| K1 [—] | **Coletor de estatísticas públicas** | Um job diário/semanal lê os `video_id` de `estado_publicacao.json` e chama `videos.list?part=statistics` (até 50 IDs por chamada, 1 unidade de cota; funciona só com **chave de API**, sem OAuth) para views/likes/comentários em D+1, D+3, D+7. Snippet no apêndice B5. | szsupun (dados do canal) | M | A | Não |
| K2 [—] | **Retenção via YouTube Analytics API** | `averageViewDuration` e `averageViewPercentage` exigem Analytics API com OAuth (escopo `yt-analytics.readonly`) — escopo extra, decisão sua. Sem isso, use K1 como aproximação. | ideia nova | M | A | Não |
| K3 [—] | **Experimento por vídeo** | Em `metricas.json`, registrar por vídeo: `formato`, `tipo_de_hook`, `voz`, `estilo_legenda`, `musica_mood`, `duração`, `série`. Depois comparar médias por categoria (mínimo ~10 vídeos por grupo). | ideia nova | M | A | Não |
| K4 [—] | **Dashboard estático** | Página HTML única (gráficos via CDN) publicada em GitHub Pages lendo `metricas.json`/estatísticas. Sem servidor e sem dependência Python — alternativa à Web UI do SaarD00/MoneyPrinter, que fazem pouco sentido num bot que roda no Actions. | SaarD00/MoneyPrinter (UI) | M | M | Não |
| K5 [~] | **Relatório semanal** | Issue ou mensagem (H8) com top 3/bottom 3 vídeos e temas. | ideia nova | P | M | Não |
| K6 [—] | **Seleção adaptativa simples** | *Epsilon-greedy* (80% melhor formato, 20% exploração) para escolher formato/voz/mood; implementação em ~30 linhas com `random`. Só depois de K1/K3 terem dados. | ideia nova | M | M | Não |
| K7 [—] | **Alertas das metas** | Transformar as metas de `docs/METRICAS.md` em checagens automáticas com aviso quando fugirem do esperado (ex.: tempo de render, taxa de rejeição no QA). | ideia nova | P | M | Não |

---

### L. Interface, CLI e integrações

Flags sugeridas (todas opcionais; combine com H6):

| Flag | Função | Origem |
|---|---|---|
| `--check` | Preflight sem gerar nada (H9) | SaarD00 |
| `--topic "…"` | Tema fixo, pulando a escolha automática | SaarD00 |
| `--runs N` / `--fail-fast` | Gerar N vídeos; parar no primeiro erro | SaarD00 |
| `--voice` / `--serie` | Escolher voz/série | SaarD00 |
| `--output` | Nome do arquivo de saída | SaarD00 |
| `--keep-cache` | Preservar intermediários | SaarD00 |
| `--privacy` / `--publish-at` | Privacidade e horário de publicação (F2) | SaarD00 |
| `--resume <run_id>` / `--regenerate-*` | Retomada e regeneração (G1, G2) | aaurelions |
| `--preview` | Gera 5 s (frames + áudio) para iterar o visual rápido | ideia nova |

**REST/MCP (gyori).** Expor o pipeline como API/MCP só faz sentido com servidor. Em Actions, `repository_dispatch` (H7) cobre o caso "n8n/agente dispara um vídeo". **Web UI (SaarD00 usa Flask com `APP_PASSWORD`)**: Flask seria dependência nova sem necessidade no seu fluxo; prefira o dashboard estático (K4).

---

### M. Ambiente de desenvolvimento

| ID | Melhoria | Detalhe | Origem | Esf. | Imp. |
|---|---|---|---|---|---|
| M1 [—] | **Dockerfile + compose** | Reprodutibilidade local (fontes DejaVu e ffmpeg já dentro) e fim dos problemas de ambiente. Esqueleto no apêndice B6. Confira que todas as dependências têm wheels para 3.14. | SaarD00, gyori, MoneyPrinter | M | M |
| M2 [✓] | **`.env.example`** | Documenta as variáveis (modelos, chaves, voz, limites do QA, `DRY_RUN`, token do YouTube). Adicionado à raiz na Fase 0; o arquivo é referência e não é carregado automaticamente pelo código. | SaarD00, gyori, MoneyPrinter | P | A |
| M3 [—] | **Script de setup** | MoneyPrinter tem `setup.sh` interativo. Como seu `OPERACAO.md` usa `.venv\Scripts\python` (Windows), faça um `setup.ps1` (cria venv, instala, copia `.env.example`, roda `--check`). | MoneyPrinter | P | M |
| M4 [—] | **Atalhos de tarefas** | `Makefile`/`justfile`/`tasks.ps1`: `test`, `dry-run`, `lint`, `check`. | ideia nova | P | B |
| M5 [—] | **`pyproject.toml` (opcional)** | MoneyPrinter usa `pyproject.toml` + `uv.lock`. Você já tem `requirements.txt` + `constraints.txt`; migrar só vale se quiser instalar mais rápido no CI. | MoneyPrinter | M | B |
| M6 [—] | **Dev container** | `.devcontainer/` com o Dockerfile de M1 para Codespaces. | ideia nova | P | B |

---

### N. Documentação

| ID | Melhoria | Detalhe | Origem | Esf. | Imp. |
|---|---|---|---|---|---|
| N1 [—] | **`docs/ARCHITECTURE.md` com diagrama** | aaurelions inclui diagrama de sequência em Mermaid (renderiza no GitHub). Faça um para o pipeline e outro para a máquina de estados (`EM_ANDAMENTO`/`PUBLICADO`/`FALHA`). | aaurelions | P | M |
| N2 [✓] | **`CLAUDE.md` enriquecido** | Atualizado na Fase 0 com comandos, mapa dos serviços, restrições de TTS/Python/dependências e regra de dry-run. | MoneyPrinter, SaarD00 | P | A |
| N3 [—] | **ADRs curtos** | `docs/adr/0001-legendas-pillow.md` (por que Pillow e não ImageMagick), `0002-estado-por-hash.md`, `0003-escopo-minimo-oauth.md`. | ideia nova | P | M |
| N4 [~] | **Troubleshooting consolidado** | SaarD00 tem "Things that will bite you" (token expira em 7 dias em modo *Testing*, cota de ~6 uploads/dia, projeto não verificado = privado). Você já documenta parte; centralize em `docs/TROUBLESHOOTING.md` com sintoma → causa → correção. MoneyPrinter também mantém `docs/troubleshooting.md`. | SaarD00, MoneyPrinter | P | M |
| N5 [~] | **Tabela de variáveis de ambiente** | `docs/CONFIGURACAO.md` (nome, obrigatório, padrão, exemplo). Gerável a partir de M2. | MoneyPrinter, gyori | P | M |
| N6 [—] | **`LICENSE`, `CONTRIBUTING.md`, `SECURITY.md`** | Ver J5. | SaarD00 | P | B |
| N7 [~] | **README com seção "Estado atual e roadmap"** | A referência a `edge-tts` está correta (único provedor, com vozes reserva do mesmo serviço); ainda falta linkar este documento/roadmap e resumir o estado atual. | ideia nova | P | M |

---

### O. Conteúdo, política e crescimento

> Verifique sempre a política **vigente** do YouTube; estes pontos refletem o que é amplamente conhecido e podem ter mudado.

| ID | Tema | Recomendação |
|---|---|---|
| O1 [~] | **Conteúdo "inautêntico"/produzido em massa** | O YouTube endureceu a monetização para conteúdo repetitivo e produzido em massa. Um bot que publica todo dia no mesmo molde é o caso típico de risco. Mitigações já previstas aqui: formatos rotativos (A2), dedupe semântico (A4), vozes/estilos por série (B1, D9), valor original no roteiro (A10), revisão humana opcional (O6). |
| O2 [—] | **Divulgação de conteúdo sintético** | Voz sintética e mídia de acervo normalmente exigem cuidado com a divulgação do uso de IA; revise a política e o campo da API (F3). |
| O3 [~] | **Direitos de mídia e música** | Só usar faixas e clipes com licença clara, registrados (C8, E1). Evite músicas "populares" que gerem Content ID. |
| O4 [~] | **Conteúdo sensível** | Lista de bloqueio e risco do passo A10; considere rejeitar temas médicos/financeiros sem fonte. |
| O5 [~] | **Cadência** | Mais vídeos não é melhor se a qualidade cair. Use K1–K3 para decidir entre 1/dia e 3/semana. |
| O6 [—] | **Modo semi-automático "aprovar antes"** | Gerar, subir como `private` com `publishAt` no futuro e notificar (H8); você revisa e só então o vídeo "libera". Se não gostar, apaga/ajusta. Reduz risco de política e de erros de TTS/legenda indo ao ar. |

---

## 4. Roadmap sugerido

### Fase 0 — Ganhos rápidos (1–2 dias)
Ordem aprovada: `M2` → `G3` → `J1` → `H8` → `H9` → `N2` → `A4` → `F1` → `E3`. M2 e N2 foram concluídos anteriormente; G3 (backup `.bak`), J1 (redação de segredos) e H8 (webhook opcional) foram concluídos. H9 oferece preflight local; consulta de cota permanece manual no Google Cloud Console. A4, F1 e E3 seguem para validação item a item com testes e `--dry-run`. H1/H2 já existiam e não exigiram mudanças. J5/N6 (licença) permanecem pendentes; nenhuma licença foi criada.

### Fase 1 — Fundação de dados (≈ 1 semana)
`A1` (roteiro por cena) · `G1` (checkpoints) · `G2` (regeneração) · `B3` (TTS por cena + cache) · `G7` (interfaces) · `I3` (testes de contrato) · `H5` (verificar LFS) · `H4` (caches)

### Fase 2 — Qualidade visual e sonora (≈ 1–2 semanas)
`C1` (ritmo de cortes) · `D1` (karaokê) · `D2` (hook card) · `D3` (transições) · `D4` (cauda/loop) · `D8` (config de estilo) · `E1` (música por mood) · `E2` (ducking) · `B2` (silêncio) · `C4` (normalização de clipes) · `I1/I2` (QA ampliado e golden frames)

### Fase 3 — Operação inteligente (≈ 1–2 semanas)
`F2` (agendamento) · `O6` (aprovar antes) · `K1–K3` (estatísticas e experimentos) · `K4` (dashboard) · `A6` (temas por dados) · `A5` (buffer de roteiros) · `F5/H11` (reconciliação) · `F7` (contador de cota)

### Fase 4 — Expansão (conforme necessidade)
`A7` (séries) · `F9` (multi-canal) · `A11` (localizações) · `C3` (provedor extra de mídia) · `C9` (mascote) · `K6` (seleção adaptativa) · `M1/M3` (Docker e setup) · `H7` (dispatch externo)

---

## 5. O que **não** copiar (e por quê)

| Item | De onde | Motivo |
|---|---|---|
| Cookie `sessionid` do TikTok | MoneyPrinter | Frágil e potencialmente contra os termos da plataforma |
| Remotion + Chromium | gyori | Troca a stack inteira; consumo alto de RAM; licença própria |
| Kokoro/`kokoro-js` | gyori | Só inglês, segundo o próprio README |
| Fila + worker + Postgres | MoneyPrinter | Infraestrutura desproporcional para um job diário no Actions |
| SQLite binário versionado no git | aaurelions | Diff/merge ruim; prefira JSON validado (G3) ou branch de estado (G4) |
| Hack "sem apóstrofos" e "exatamente 40 keywords" | szsupun | Contornos de JSON quebrado; saída estruturada resolve (A1/F1) |
| Web UI com Flask | SaarD00 | Sem uso real em fluxo de Actions; dashboard estático (K4) é mais leve |
| `rich` só para logs bonitos | aaurelions | Dependência nova sem justificativa técnica (G6) |
| Geração de vídeo por Veo | szsupun | Custo e cota altos; foge do seu modelo gratuito com B-roll de acervo |
| Ollama no CI | MoneyPrinter | O runner do Actions não tem o servidor local |

---

## Apêndice A. Checklist de verificação no código (antes de implementar)

Itens que **podem já existir** — confirme antes de gastar tempo:

- [x] O upload do YouTube usa protocolo *resumable* (`chunksize=-1`), mas não tem retry/backoff; timeout mantém `EM_ANDAMENTO` e 403 recebe classificação genérica. Isso não descreve nem altera o fallback HTTP 403 do Pexels.
- [x] O render é chamado uma vez, sem retries. Gemini e TTS têm retries próprios.
- [x] Os trechos de B-roll têm alvo de 6 s e mínimo final de 3 s; agrupam grupos de legenda delimitados por frase/pausa, respeitando o teto de segmentos.
- [x] Legendas sincronizadas palavra a palavra via Whisper/Pillow, agrupadas em blocos de 3–5 palavras; a palavra ativa ganha destaque e animação.
- [x] TTS: Edge TTS é o único provedor; as vozes de reserva também usam Edge TTS.
- [x] `fundo.mp4` tem ~218 MB e está em LFS; `musica.mp3` tem ~6 MB e é Git comum. O workflow cacheia objetos LFS; uso mensal precisa ser consultado em Settings → Billing.
- [x] O redator agora mascara parâmetros `?key=`, cabeçalhos `Authorization` e mensagens de exceções do `requests` (teste com URL fictícia).
- [x] Os JSONs usam escrita atômica e versão `versao`; desde G3, cada gravação preserva a versão JSON válida anterior em `.bak`.
- [x] `.env.example` existe na raiz desde a Fase 0.

---

## Apêndice B. Snippets de apoio

### B1. Schema de roteiro por cena (JSON Schema, resumido)

```json
{
  "type": "object",
  "required": ["titulo", "formato", "hook", "cenas", "descricao", "hashtags", "tags"],
  "properties": {
    "titulo": {"type": "string", "maxLength": 100},
    "formato": {"type": "string", "enum": ["listicle", "mito_vs_fato", "voce_sabia", "mini_historia", "pergunta_resposta"]},
    "hook": {"type": "string", "description": "Fala dos 3 primeiros segundos, sem saudação"},
    "hook_na_tela": {"type": "string", "maxLength": 40},
    "cenas": {
      "type": "array", "minItems": 5, "maxItems": 10,
      "items": {
        "type": "object",
        "required": ["narracao", "consultas_visuais_en", "humor", "duracao_estimada_s"],
        "properties": {
          "narracao": {"type": "string"},
          "consultas_visuais_en": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "string"}},
          "humor": {"type": "string", "enum": ["sad","melancholic","happy","euphoric","excited","chill","uneasy","angry","dark","hopeful","contemplative","quirky"]},
          "duracao_estimada_s": {"type": "number", "minimum": 2, "maximum": 9},
          "palavras_enfase": {"type": "array", "items": {"type": "string"}},
          "texto_na_tela": {"type": "string"}
        }
      }
    },
    "descricao": {"type": "string", "maxLength": 4500},
    "hashtags": {"type": "array", "minItems": 3, "maxItems": 5, "items": {"type": "string"}},
    "tags": {"type": "array", "items": {"type": "string"}}
  }
}
```

Validar também em código: soma de `duracao_estimada_s` entre 20 e 55 s; `tags` somando ≤ 500 caracteres.

### B2. Comandos ffmpeg úteis

```bash
# Remover silêncios longos mantendo um respiro curto (B2)
ffmpeg -i voz.wav -af "silenceremove=stop_periods=-1:stop_duration=0.35:stop_threshold=-42dB:stop_silence=0.15" voz_limpa.wav

# Ducking: música abaixa quando a voz fala (E2). Ajuste os valores de ouvido.
ffmpeg -i voz.wav -i musica.mp3 -filter_complex \
"[0:a]asplit=2[voz][sc];[1:a]volume=0.35[mus];[mus][sc]sidechaincompress=threshold=0.04:ratio=10:attack=15:release=350[duck];[voz][duck]amix=inputs=2:duration=first:dropout_transition=0[out]" \
-map "[out]" mix.wav

# Normalização de loudness no arquivo final (E3)
ffmpeg -i video_final.mp4 -af loudnorm=I=-14:TP=-1.5:LRA=11 -c:v copy video_norm.mp4

# QA: quadros pretos e congelados (I1)
ffmpeg -i video_final.mp4 -vf "blackdetect=d=0.5:pix_th=0.10" -an -f null - 2>&1 | grep black_start
ffmpeg -i video_final.mp4 -vf "freezedetect=n=-60dB:d=1.5" -an -f null - 2>&1 | grep freeze_start

# Encode padrão para Actions (D7)
ffmpeg -i entrada.mp4 -c:v libx264 -preset veryfast -crf 21 -pix_fmt yuv420p -c:a aac -b:a 160k -movflags +faststart saida.mp4
```

Observação: se processar o áudio (silêncio/ducking), faça a **transcrição depois**, para que os timestamps das legendas correspondam ao áudio final.

### B3. Upload agendado (F2/F3)

```python
body = {
    "snippet": {
        "title": titulo,                      # <= 100 caracteres
        "description": descricao + f"\n\nref:{hash12}",   # marcador p/ F5
        "tags": tags,                         # soma <= 500 caracteres
        "categoryId": "27",                   # ajuste ao nicho
        "defaultLanguage": "pt-BR",
        "defaultAudioLanguage": "pt-BR",
    },
    "status": {
        "privacyStatus": "private",           # exigido para usar publishAt
        "publishAt": "2026-12-12T18:00:00Z",  # UTC
        "selfDeclaredMadeForKids": False,
        # + campo de divulgação de conteúdo sintético (confirme o nome na referência da API)
    },
}
```

### B4. Workflow — trechos recomendados (H1/H2)

```yaml
concurrency:
  group: publicar-shorts
  cancel-in-progress: false      # nunca cancelar um upload em andamento

permissions:
  contents: read                 # padrão restrito

jobs:
  publicar:
    runs-on: ubuntu-latest
    timeout-minutes: 45
    permissions:
      contents: write            # somente para persistir o estado
    steps:
      - uses: actions/checkout@v4   # fixe por SHA em produção
      - uses: actions/setup-python@v5
        with:
          python-version: "3.14"
          cache: pip
      - run: python -m pip install -r requirements.txt -c constraints.txt
      - run: python bot_main.py --check        # H9: falha cedo, antes de gastar cota
      - run: python bot_main.py
```

### B5. Estatísticas públicas com chave de API (K1)

```python
import requests

def estatisticas(video_ids: list[str], api_key: str) -> dict:
    r = requests.get(
        "https://www.googleapis.com/youtube/v3/videos",
        params={"part": "statistics", "id": ",".join(video_ids[:50]), "key": api_key},
        timeout=20,
    )
    r.raise_for_status()
    return {i["id"]: i["statistics"] for i in r.json().get("items", [])}
```

(1 unidade de cota por chamada; não traz retenção, ver K2. Lembre de mascarar `key=` nos logs, J1.)

### B6. Dockerfile (M1)

```dockerfile
FROM python:3.14-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt
COPY . .
ENTRYPOINT ["python", "bot_main.py"]
CMD ["--dry-run"]
```

### B7. `.env.example` (M2) — confira os nomes reais no código

```dotenv
# --- Roteiro (Gemini) ---
GEMINI_API_KEY=
GEMINI_MODELS=                 # lista de modelos, ordem de tentativa
# GEMINI_API_KEYS=k1,k2        # rotação de chaves (A8)

# --- Voz ---
TTS_VOICE=pt-BR-AntonioNeural

# --- Mídia ---
PEXELS_API_KEY=
PEXELS_MAX_DOWNLOADS=6

# --- YouTube ---
YOUTUBE_TOKEN_JSON=            # JSON autorizado com refresh_token (escopo youtube.upload)
YOUTUBE_API_KEY=               # só para estatísticas públicas (K1)

# --- Execução ---
DRY_RUN=1
```

---

## Apêndice C. Fontes

- Seu repositório: https://github.com/YOUTBMAT/bot-shorts-yt (README, `CLAUDE.md`, `docs/OPERACAO.md`)
- https://github.com/SaarD00/AI-Youtube-Shorts-Generator
- https://github.com/aaurelions/short-video-maker
- https://github.com/szsupun/YoutubeAI
- https://github.com/FujiwaraChoki/MoneyPrinter
- https://github.com/gyoridavid/short-video-maker
