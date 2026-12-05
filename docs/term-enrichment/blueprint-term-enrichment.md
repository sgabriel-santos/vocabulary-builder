# Blueprint Técnico — Enriquecimento por IA (E2)

> Entrega **E2** (F-02, F-03). Documento autocontido; derivado do [FRD](frd-term-enrichment.md), resumido na seção 1.6. Fases 1–3 aprovadas pelo usuário (2026-12-02/03); Fase 4 (autovalidação) aguardando aprovação.

## 1. Contexto

### 1.1 O que a funcionalidade resolve

Entrega E2 (F-02 enriquecimento por IA, F-03 frases de exemplo). Cada termo `pending` entra numa fila no Postgres; um worker em segundo plano chama um LLM (via port) e grava o enriquecimento validado (sentidos, IPA, registro, colocações, confusões, CEFR, frases), troca o texto pelo lema (ou propõe fusão), sempre dentro de um limite diário de custo em US$, registrando cada chamada.

### 1.2 Decisões tomadas no blueprint

| Decisão | Escolha | Observação |
|---|---|---|
| Onde roda o processamento | Serviço `worker` próprio no compose de produção, mesma imagem `api` (`python -m app.workers`) | Já previsto no ADR 0010; vira ADR 0014 junto com a fila |
| Fila (q4) | O próprio termo é o item da fila: colunas em `terms` + `FOR UPDATE SKIP LOCKED` | Sem tabela `jobs` genérica |
| Provedor de LLM (q5) | **Gemini**, SDK oficial `google-genai` (3.7.0 resolve em Python 3.14) | Sem comparação entre modelos: começa pelo modelo mais barato e acompanha a qualidade. Vira ADR 0015 |
| Pagamento do Gemini | Pagar pelo uso (faturamento do Cloud, pré-pagamento mínimo de US$ 5), sem assinatura Google AI Pro | O usuário pediu ajuda para configurar billing e chave na etapa de deploy |
| Modelo e preço por token | Variáveis de ambiente (`LLM_MODEL`, `LLM_INPUT_USD_PER_MTOK`, `LLM_OUTPUT_USD_PER_MTOK`) | Tabela no banco adiada até haver vários modelos por operação ou tela de escolha |
| Processamento | Sequencial (um termo por vez, um worker) | Simplifica a tolerância do RN-014 |
| Atualização da tela (RF-016) | Polling do TanStack Query a cada ~3 s enquanto houver termo `pending`/`enriching` visível | **Evolução futura:** trocar por push do servidor (WebSocket ou SSE) |

Interpretações do FRD confirmadas pelo usuário:

1. RN-011 só vale para termos `ready`. Um termo `failed` que guarda edições só chegou lá por reprocessamento manual confirmado; uma ocorrência nova o reenfileira.
2. Custo médio (RF-018): soma de todas as chamadas (retentativas e correção incluídas) de cada processamento concluído em `ready` ou `unrecognized`, dividida pelo número desses processamentos. Processamentos que terminaram em `failed` não entram.
3. O sentido da ocorrência fica na própria ocorrência (`occurrences.sense_index`); ocorrência nova num termo editado fica sem sentido até o próximo processamento.
4. Enriquecimento em JSONB (`term_enrichments`), frases em `example_sentences`, configurações em `user_settings`.
5. Worker sequencial + polling de ~3 s.

Escolhas da decomposição aprovadas pelo usuário:

1. Limite diário atingido no meio de um processamento (entre chamadas): o termo volta para `pending` na mesma posição, em vez de `failed` (FRD: "antes de cada chamada").
2. Editar o enriquecimento e adicionar frases próprias é permitido sempre que houver enriquecimento, inclusive durante um reprocessamento (o FRD prevê que o resultado novo sobrescreve a edição feita durante o reprocessamento).
3. A validação de que a frase de exemplo contém o termo é tolerante: basta uma palavra do lema ou das formas flexionadas (aceita *give it up*).
4. "Fusão alterada em outra aba" é detectada comparando `target_id` e o texto do alvo enviados pelo cliente.
5. Modelo padrão no `.env.example`: `gemini-2.5-flash-lite`. Ressalva da documentação do Google: *"Access to `gemini-2.5-flash-lite` requires prior Gemini 2.5 model usage"*; para conta nova, a alternativa é `gemini-3.1-flash-lite` (shutdown anunciado para 2027-05-07; substituto `gemini-3.5-flash-lite`).
   **Atualização (2026-12-03, T-020):** a conta nova recebeu `404 NOT_FOUND` (*"no longer available to new users"*) no `gemini-2.5-flash-lite`. Testados com o prompt e o schema reais, `gemini-3.5-flash-lite` e `gemini-3.1-flash-lite` responderam sem `400 INVALID_ARGUMENT`. O usuário escolheu o **`gemini-3.5-flash-lite`** (0,30 / 2,50; `LLM_THINKING_LEVEL=minimal`), sem data de desligamento; o 3.1 sai em 2027-05-07. Medição em `gave up` com frase de contexto: 836 tokens de entrada, 616 de saída, US$ 0,0018 e 2,8 s.
6. Sem adapter de LLM falso para o `just dev`: em dev o worker usa a chave real (custo de centavos); sem chave, os termos terminam `failed` (RN-009).

### 1.3 Fatos verificados sobre o Gemini (2026-12-02)

- Assinatura Google AI Pro não cobre chamadas por chave de API de apps externos; dá US$ 10/mês em créditos do Cloud (válidos por 12 meses) que pagam a API com chave paga. Exige faturamento com pré-pagamento de US$ 5 e saldo > 0.
- Plano gratuito da API: conteúdo usado para melhorar os produtos do Google, com revisão humana. Plano pago: *"Google doesn't use your prompts … or responses to improve our products"*.
- Preços (US$ por 1M tokens, padrão): `gemini-2.5-flash-lite` 0,10 / 0,40; `gemini-3.1-flash-lite` 0,25 / 1,50; `gemini-3.5-flash-lite` 0,30 / 2,50. Tokens de raciocínio são cobrados como saída.
- Estimativa: ~1.500 tokens de entrada e ~1.500 de saída por termo → ~US$ 0,0008/termo no 2.5 Flash-Lite; backlog de 1.000 termos ≈ US$ 0,75–2,60 conforme o modelo. Medido no 3.5 Flash-Lite (T-020): ~850 / ~650 tokens → ~US$ 0,002/termo.
- SDK: `genai.Client(api_key=...)`, `await client.aio.models.generate_content(model, contents, config=types.GenerateContentConfig(response_mime_type="application/json", response_json_schema=..., thinking_config=..., temperature=...))`; `HttpOptions(timeout, retry_options=HttpRetryOptions(attempts=...))`; uso em `usage_metadata.prompt_token_count`, `candidates_token_count`, `thoughts_token_count`; erros `google.genai.errors.APIError` com `.code`.
- Saída estruturada: `minItems`/`maxItems` são respeitados; `minLength`/`maxLength` são ignorados pelo servidor (a validação Pydantic cobre; falha → RN-008).
- Raciocínio: 2.5 Flash-Lite vem desligado; 3.x Flash-Lite aceita `thinking_level="minimal"`.
- A verificar na implementação: unidade de `HttpOptions.timeout` e como desligar as retentativas internas do SDK (`attempts=1`?).

Fontes: [Google AI plans](https://ai.google.dev/gemini-api/docs/google-ai-plans), [créditos no AI Studio](https://blog.google/innovation-and-ai/technology/developers-tools/google-cloud-credits-gdp-ai-studio/), [Developer Program FAQ](https://developers.google.com/profile/help/benefits), [pricing](https://ai.google.dev/gemini-api/docs/pricing), [terms](https://ai.google.dev/gemini-api/terms), [models](https://ai.google.dev/gemini-api/docs/models), [deprecations](https://ai.google.dev/gemini-api/docs/deprecations), [thinking](https://ai.google.dev/gemini-api/docs/thinking), [structured output](https://ai.google.dev/gemini-api/docs/structured-output), [python-genai](https://googleapis.github.io/python-genai/).

### 1.4 Arquitetura relevante (estado após a E1)

- Backend em camadas: `domain/` puro (`domain/terms.py` com `TermStatus`, `TermType`, normalização `normalize_term`/`display_text`, `append_notes`); `application/terms/` com casos de uso usando `AsyncSession` direto; `ports/` com `Clock` e `PasswordHasher`; `adapters/db/models/` (`Term`, `Occurrence`, `User`, `Session`); `api/v1/terms.py` com erros estruturados (`ErrorResponse{detail{code, field, max, existing_term}}`) em `api/v1/errors.py`.
- Migrações até `0002_terms`. Testes: `unit`, `integration`, `api` com Postgres via testcontainers e `join_transaction_mode="create_savepoint"`; fakes em `tests/fakes/`.
- Frontend: rotas finas em `routes/_authenticated/`, telas em `features/terms/`, hooks com `$api` (openapi-react-query), search params tipados (`q`, `sort`), `AppShell` com navegação.
- Produção: `deploy/compose.prod.yaml` (`db`, `migrate`, `api`, `web`); `deploy.sh` faz `pull` + `up -d --remove-orphans` + smoke test em `/api/v1/health`. Segredos em `/opt/vocab/deploy/secrets/` (montados em `/run/secrets/`); configuração em `/opt/vocab/.env`.

### 1.5 Stack e convenções

| Item | Valor |
|---|---|
| Backend | Python 3.14, uv, FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2.0 async, psycopg 3, Alembic, structlog |
| Frontend | Node 26, pnpm, React, TS strict, Vite, TanStack Router/Query, openapi-fetch + openapi-react-query, Tailwind v4, shadcn/ui (Base UI) |
| Banco | PostgreSQL 18 |
| LLM | Gemini via `google-genai` (somente no adapter) |
| Testes backend | `tests/unit/` (sem banco), `tests/integration/` (Postgres via testcontainers), `tests/api/` (app via `httpx.AsyncClient`, fixtures `client`, `user`, `fake_clock`); fakes em `tests/fakes/` |
| Testes frontend | Vitest + Testing Library + MSW (`openapi-msw`) |
| Comandos | `just lint`, `just typecheck`, `just test`, `just gen-client`, `just migrate`, `just migration "<msg>"`, `just dev` |

Convenções: código, nomes, endpoints e commits em inglês; documentação e interface em pt-BR; JSON em `snake_case`; tabelas no plural; regras em `domain/`/`application/`, nunca nos routers; provedores externos só via port, com fake; lógica de tempo via `Clock`; validação de negócio no domínio produz um código de erro que o frontend traduz (`error-messages.ts`); comentários só para o *porquê*; arquivos gerados (`schema.d.ts`, `routeTree.gen.ts`) não são editados à mão; nenhuma API paga em testes automatizados; segredos nunca em código, imagem, frontend ou logs. Commits em Conventional Commits, com aprovação do usuário antes de cada um.

### 1.6 Requisitos do FRD (resumo)

| ID | Resumo |
|---|---|
| RF-001 | Todo termo `pending` entra na fila, inclusive o backlog da E1; captura e lote não esperam a IA (< 300 ms) |
| RF-002 | Processar: envia termo, frases de contexto, nível e interesses; resultado validado vira o enriquecimento; termo `ready`; aplica lema (RN-005–007), frases (RN-012) e sentido das ocorrências (RN-003) |
| RF-003 | Reprocessamento automático ao receber ocorrência (captura ou lote), ao editar o texto e ao sobreviver a uma fusão |
| RF-004 | Reprocessamento manual de `ready`/`failed`/`unrecognized`; confirmação quando há edições; recusado com limite atingido |
| RF-005 | "Reprocessar todos com falha" na lista quando há `failed`; recusado com limite atingido |
| RF-006 | Detalhe exibe todos os campos; traduções ocultas até tocar; sentido de cada ocorrência; "Processando…" em `pending`/`enriching` |
| RF-007 | Editar definição e tradução por sentido, IPA, tipo, registro; termo fica "com edições manuais" até o próximo processamento concluído |
| RF-008 | Excluir frase da IA; adicionar, editar e excluir frase própria; frases de contexto exibidas, não copiadas |
| RF-009 | Colisão do lema: termo `ready` com texto original e aviso "Já existe *Y*. Fundir os dois?" no detalhe e na lista |
| RF-010 | Fundir: sobrevive o termo existente; ocorrências, frases próprias e notas vão para ele; absorvido excluído; sobrevivente reprocessado (aviso se tiver edições); texto, origem e data do sobrevivente inalterados; tudo ou nada |
| RF-011 | Manter separados: aviso some; texto confirmado; não volta a propor |
| RF-012 | Não reconhecido e sem correção → `unrecognized`, sem enriquecimento; mensagem; editar o texto reprocessa |
| RF-013 | Lista mostra tipo e tradução do sentido principal |
| RF-014 | Selos: Processando, Falhou, Não reconhecido, Fusão pendente |
| RF-015 | Filtro por status combinado com busca e ordenação |
| RF-016 | Lista e detalhe se atualizam sozinhos enquanto há termos `pending`/`enriching` |
| RF-017 | Tela de configurações: nível, interesses, limite diário, gasto e custo médio |
| RF-018 | Gasto de hoje × limite; custo médio por processamento concluído (`ready`/`unrecognized`) nos últimos 30 dias, com as tentativas anteriores |
| RF-019 | Nível e interesses vigentes no momento do processamento orientam definições e frases |
| RF-020 | Cada chamada registrada (provedor, modelo, operação, termo, tokens, latência, custo, sucesso/erro); enriquecimento guarda provedor, modelo e versão do prompt |
| RN-001 | Sempre até 5 sentidos comuns (ordem de frequência) e 3–5 frases, com ou sem contexto |
| RN-002 | Sentido usado por ocorrência e fora dos comuns é incluído além dos 5 |
| RN-003 | Cada ocorrência com frase ↔ exatamente um sentido, refeito a cada processamento; editar/excluir ocorrência não reprocessa |
| RN-004 | Formas flexionadas relevantes; lista vazia quando não há flexão |
| RN-005 | Forma canônica diferente do texto atual → texto passa a ser ela (lema ou correção de grafia), salvo RN-006/RN-007; "Corrigido de *X*" |
| RN-006 | Forma canônica igual a outro termo → texto não muda, proposta de fusão; outro termo excluído → proposta descartada |
| RN-007 | Texto editado pelo usuário ou fusão recusada → texto confirmado, IA não troca; exceção: edição de termo `unrecognized` |
| RN-008 | Resposta inválida → uma chamada de correção com o erro; inválida de novo → `failed` |
| RN-009 | Falha transitória: até 3 tentativas com espera crescente → `failed`; falha de configuração → `failed` sem retentativa, com log |
| RN-010 | Nunca dois processamentos simultâneos; disparos durante `enriching` geram um único processamento extra; disparos em `pending` não duplicam |
| RN-011 | Termo com edições manuais não é reprocessado por gatilho automático (aviso "Há contexto novo…"), exceto fusão confirmada |
| RN-012 | Processamento concluído substitui todas as frases da IA (inclusive excluídas); frases próprias e de contexto intocadas |
| RN-013 | Fila por ordem de entrada, sem prioridade; termo `pending` mantém a posição |
| RN-014 | Dia de Brasília; gasto = soma das chamadas do dia (falhas incluídas); limite atingido → nada começa, termos ficam `pending`; retoma na virada; excesso de uma chamada aceito; pedidos manuais recusados; limite zero pausa |
| RN-015 | Mudar nível, interesses ou limite não reprocessa; limite abaixo do gasto pausa até o dia seguinte |
| RN-016 | Custo = tokens × preço do modelo na configuração; sem tokens → zero |
| RN-017 | Tudo pertence ao usuário autenticado; fusão só entre termos do mesmo usuário |

**Critérios de aceite da entrega:**

1. Os termos da E1 são enriquecidos sem ação do usuário, ao longo de um ou mais dias conforme o limite, e a captura continua abaixo de 300 ms.
2. Termo capturado só com a palavra recebe sentidos, formas, IPA, registro, colocações, confusões, CEFR e 3–5 frases; com frase de contexto, a ocorrência mostra o sentido.
3. `gave up` vira `give up` com a ocorrência mostrando *gave up*; se `give up` existir, aparece a proposta; fundir junta ocorrências e notas; manter separados não volta a propor.
4. `asdf` termina "não reconhecido"; `recieve` vira `receive` com a indicação de correção.
5. Com o provedor fora do ar, o termo termina "falhou" após as retentativas e pode ser reprocessado individualmente ou em grupo.
6. Editar os campos permitidos persiste; reprocessar pede confirmação e substitui; ocorrência nova em termo editado não reprocessa sozinha.
7. Frases da IA podem ser excluídas e frases próprias adicionadas; reprocessar preserva as próprias.
8. Ao atingir o limite, o processamento para, pedidos manuais são recusados com mensagem e tudo retoma sozinho no dia seguinte.
9. A tela de configurações altera nível, interesses e limite e mostra gasto de hoje e custo médio; cada chamada fica registrada com tokens, latência e custo.
10. A lista mostra selos e tradução curta, filtra por status e se atualiza sozinha enquanto há termos processando.

## 2. Modelos de Dados (migração `0003_enrichment`)

### 2.1 `terms` — alterações

| Coluna | Tipo | Padrão | Origem | Uso |
|---|---|---|---|---|
| `status` (check) | + `unrecognized` | | RF-012 | |
| `queued_at` | timestamptz, nula | | RF-001, RN-013 | Posição na fila; preenchida ao entrar em `pending`. Índice parcial `WHERE status='pending'` |
| `reprocess_requested` | bool | false | RN-010 | Gatilho recebido durante `enriching`; gera um único processamento extra no fim |
| `processing_id` | uuid, nula | | RF-020, RN-010 | Processamento em curso; agrupa as chamadas no registro |
| `text_confirmed` | bool | false | RN-007, RF-011 | |
| `merge_target_id` | uuid FK `terms.id` `ON DELETE SET NULL` | | RF-009, RN-006 | Proposta de fusão aberta; some sozinha se o outro termo for excluído |
| `new_context_pending` | bool | false | RN-011 | Aviso "Há contexto novo…" |
| `spelling_corrected_from` | varchar(200), nula | | RN-005 | "Corrigido de *recieve*" |
| `term_type` | já existe | | RF-013 | Cópia do tipo do payload, para a lista |

Migração do backlog: `UPDATE terms SET queued_at = created_at WHERE status = 'pending'` (RF-001, ordem de entrada).

### 2.2 `term_enrichments` (novo, 1:1 com o termo)

`id`, `term_id` (único, FK cascade), `payload` JSONB, `provider`, `model`, `prompt_version`, `edited_by_user` bool (RF-007), `created_at`, `updated_at`. Origem: RF-002, RF-006, RF-007, RF-020. O payload guarda o enriquecimento da seção 2.7 sem os campos de controle (reconhecido, correção de grafia, sentido por ocorrência). Termo → `unrecognized`: linha excluída. Termo → `failed`: linha mantida.

### 2.3 `occurrences` — alteração

`sense_index` smallint, nula: índice do sentido no payload (RN-003).

### 2.4 `example_sentences` (novo)

`id`, `term_id` (FK cascade, indexado), `text` varchar(300), `translation_pt` varchar(300) nula, `origin` (`ai_generated` | `user_written`), `position` smallint, `created_at`. Origem: RF-008, RN-012, seção 2.8.2. Frases de contexto não são copiadas; vêm das ocorrências.

### 2.5 `user_settings` (novo, 1:1 com `users`)

`user_id` (PK e FK cascade), `cefr_level` (padrão `B1`, check A1–C2), `interests` varchar(500) nula, `daily_cost_limit_usd` numeric(4,2) (padrão 0.50, check 0–10), `updated_at`. Origem: RF-017, RF-019, seção 2.8.3. Leitura devolve os padrões quando a linha não existe; `PUT` faz upsert.

### 2.6 `provider_call_logs` (novo)

`id`, `user_id` (FK cascade), `term_id` (FK `SET NULL`: o gasto de termo excluído continua contando no dia), `processing_id`, `provider`, `model`, `operation` (`enrich_term` | `enrich_term_repair`), `input_tokens` e `output_tokens` (nulos; saída inclui raciocínio), `latency_ms`, `estimated_cost_usd` numeric(12,8), `success`, `error_code`, `error_message` (truncada), `processing_outcome` (nula; preenchida no fim com `ready`/`unrecognized`/`failed`), `created_at`. Índice `(user_id, created_at)`. Origem: RF-018, RF-020, RN-014, RN-016.

### 2.7 Schema da resposta da IA (Pydantic, `app/domain/enrichment.py`)

```
recognized: bool
canonical_form: str|None (1–200)          is_spelling_correction: bool
term_type: TermType                        ipa_us: str (≤200)
senses: [ {part_of_speech ≤30, definition_en ≤300, translation_pt ≤200, is_common: bool} ]
occurrence_senses: [ {occurrence: int (1-based), sense: int (1-based)} ]
inflections: [str]                         register / cefr_level / frequency: enums
collocations ≤8 · synonyms ≤6 · antonyms ≤6
common_confusions ≤3 [{term, explanation_pt ≤300}]
example_sentences 3–5 [{text ≤300, translation_pt ≤300}]
```

Campos de conteúdo opcionais no JSON Schema e obrigatórios quando `recognized` é verdadeiro. Validação cruzada com o pedido, cujas mensagens alimentam a chamada de correção (RN-008):

- RN-001/RN-002: 1 a 5 sentidos `is_common`, mais sentidos extras, cada um usado por alguma ocorrência;
- RN-003: cada ocorrência com frase aparece exatamente uma vez, apontando para sentido existente;
- frases de exemplo: cada uma contém ao menos uma palavra da forma canônica ou das formas flexionadas.

Enums: `register` (`formal`, `neutral`, `informal`, `slang`, `offensive`, `technical`), `cefr_level` (`A1`–`C2`), `frequency` (`very_common`, `common`, `uncommon`, `rare`), `term_type` (o `TermType` existente: `word`, `phrasal_verb`, `idiom`, `collocation`, `slang`, `acronym`, `other`).

`recognized=false` sem `canonical_form` → `unrecognized` (demais campos ignorados). `recognized=false` com `canonical_form` é tratado como reconhecido com correção de grafia (a IA propôs uma grafia). IPA na variante americana. Frases de exemplo variam sentidos e estruturas, usam vocabulário compatível com o nível e, quando possível, temas dos interesses do usuário.

### 2.8 Validações de entrada e mensagens

#### 2.8.1 Edição do enriquecimento (`PATCH /terms/{id}/enrichment`)

| Campo | Validação | Código |
|---|---|---|
| Definição em inglês (por sentido) | 1 a 300 caracteres após `strip` | `field_required` / `too_long` (`field`, `max`) |
| Tradução de apoio (por sentido) | 1 a 200 caracteres após `strip` | idem |
| Índice do sentido | existente no payload | `invalid_sense` |
| IPA | até 200; vazio permitido | `too_long` |
| Tipo do termo / registro | valores da seção 2.7 | 422 do schema |

Não é possível adicionar, remover ou reordenar sentidos.

#### 2.8.2 Frase própria

| Campo | Validação | Código |
|---|---|---|
| Texto | obrigatório; 1 a 300 caracteres após `strip` | `sentence_required` / `too_long` |
| Tradução | opcional; até 300; vazia vira nula | `too_long` |

#### 2.8.3 Configurações

| Campo | Padrão | Validação | Código |
|---|---|---|---|
| Nível (CEFR) | `B1` | `A1` a `C2` | `invalid_cefr` |
| Interesses | vazio | até 500 caracteres; vazio vira nulo | `too_long` |
| Limite diário (US$) | `0.50` | de `0.00` a `10.00`, até 2 casas decimais | `invalid_cost_limit` |

#### 2.8.4 Mensagens ao usuário (pt-BR, no frontend)

| Situação / código | Mensagem |
|---|---|
| `daily_limit_reached` | "Limite diário de IA atingido (US$ *limite*). O enriquecimento volta amanhã ou ao aumentar o limite." |
| Lista com limite atingido e termos processando | "Limite diário atingido; os termos restantes serão processados amanhã." |
| Termo `failed` | "Não foi possível enriquecer este termo. Tente reprocessar." |
| Termo `unrecognized` | "Não reconhecemos *X* como um termo em inglês. Corrija o texto ou exclua o termo." |
| Correção de grafia aplicada | "Corrigido de *X*" |
| Texto confirmado diferente do lema | "Forma base: *X*" |
| Proposta de fusão | "Já existe *Y*. Fundir os dois?" (com link para *Y*) |
| Confirmação de fusão com edições no sobrevivente | "*Y* será reprocessado e suas edições nele serão substituídas." |
| Contexto novo em termo editado | "Há contexto novo. Reprocessar substituirá suas edições." |
| Confirmação de reprocessamento com edições | "Reprocessar substituirá suas edições em *X*. Continuar?" |
| `merge_stale` | "Não foi possível fundir: o termo *Y* mudou. Atualize a página." |
| `notes_overflow` (fusão) | "As notas dos dois termos ultrapassariam 2000 caracteres. Edite as notas antes de fundir." |
| Erro inesperado na fusão | "Não foi possível fundir os termos. Tente novamente." |
| `field_required` / `too_long` na edição | "*Campo* aceita de 1 a *N* caracteres." |
| `sentence_required` / `too_long` na frase | "A frase precisa ter de 1 a 300 caracteres." |
| `invalid_cost_limit` | "Informe um valor entre US$ 0,00 e US$ 10,00." |
| `term_processing` | "Este termo já está sendo processado." |
| `no_enrichment` / `sentence_not_editable` / `no_merge_proposal` | "Atualize a página e tente novamente." |

## 3. Componentes e Módulos

### 3.1 Backend — novos

| Módulo | Responsabilidade | Requisitos |
|---|---|---|
| `domain/enrichment.py` | Enums, schema da IA, validação cruzada, decisão de texto/lema, custo, janela do dia em Brasília, regra de gatilho | RN-001–RN-008, RN-011, RN-014, RN-016 |
| `ports/llm.py` | `LLMProvider` (Protocol): `generate_json(system, user, json_schema, history) -> LLMResult(text, input_tokens, output_tokens, latency_ms)`; exceções `LLMTransientError`, `LLMConfigError`; atributos `provider`, `model` | RN-009 |
| `adapters/llm/gemini.py` | `client.aio.models.generate_content`, `response_json_schema`, raciocínio mínimo, timeout, retentativas do SDK desligadas. Classificação: 429, 5xx, timeout → transitório; 400, 401, 403, 404 → configuração | q5 |
| `application/enrichment/prompts/enrich_term_v1.md` + `prompt.py` | Prompt versionado (`PROMPT_VERSION = "enrich_term.v1"`): termo, ocorrências numeradas, nível, interesses. Em `application/` por não depender do provedor | RF-002, RF-019 |
| `application/enrichment/triggers.py` | `request_processing(term, reason)` chamado por captura, lote, edição, fusão e pedido manual | RF-003–RF-005, RN-010, RN-011, RN-013 |
| `application/enrichment/budget.py` | Gasto de hoje, limite, limite atingido, custo médio | RN-014, RF-018 |
| `application/enrichment/process.py` | `claim_next`, `run_processing` (chamadas, retentativas, correção, registro), `apply_result`, `mark_failed` | RF-002, RN-005–RN-009, RN-012, RN-014 |
| `application/enrichment/{edit,sentences,merge,reprocess,settings,get}.py` | Casos de uso da interface | RF-004–RF-011, RF-017 |
| `workers/__main__.py` + `workers/enrichment.py` | Loop: na partida devolve `enriching` → `pending`; consulta a fila a cada 5 s; um termo por vez; encerra com segurança no SIGTERM; arquivo de heartbeat para o healthcheck | RF-001, RN-013, RN-014 |
| `api/v1/enrichment.py`, `api/v1/settings.py` + schemas | Rotas da seção 4 | |
| `tests/fakes/llm.py` | `FakeLLMProvider` com respostas/exceções roteirizadas e registro das chamadas | |

### 3.2 Backend — alterados

- `application/terms/capture.py` e `bulk_import.py`: termo novo recebe `queued_at`; termo existente com ocorrência nova chama `request_processing` (RF-003).
- `application/terms/update_term.py`: texto alterado vira confirmado (exceto em `unrecognized`), limpa `spelling_corrected_from`, chama `request_processing`.
- `application/terms/list_terms.py`: status, tipo, tradução principal (`payload->'senses'->0->>'translation_pt'`), filtro, fusão pendente.
- `application/terms/get_term.py`: enriquecimento, frases, sentidos, avisos.
- `domain/terms.py`: `TermStatus.UNRECOGNIZED`.
- `core/config.py`: variáveis do LLM e do worker. `core/container.py`: provider do `LLMProvider`. `api/v1/errors.py`: novos códigos.
- `pyproject.toml`: `google-genai`, `tzdata` (a imagem slim pode não ter a base de fusos).

### 3.3 Frontend

- Novos em `features/enrichment/`: `EnrichmentView` (sentidos, tradução revelada ao toque), `EnrichmentEditForm`, `SentenceList` (IA, próprias, de contexto), `MergeBanner`, `ReprocessButton`, `StatusBadge`, `ProcessingNotice`, hooks de mutação.
- Novos: `features/settings/SettingsForm.tsx`, rota `routes/_authenticated/settings.tsx`.
- Alterados: `TermList` (selos, tipo, tradução, polling, "Reprocessar com falha"), `TermListToolbar` + `search-params` (filtro `status`), `TermDetail` e `OccurrenceItem` (sentido da ocorrência), `AppShell` (link "Configurações"), `error-messages.ts`.

### 3.4 Infra, configuração e documentação

- `deploy/compose.prod.yaml`: serviço `worker` (mesma imagem, `python -m app.workers`, segredo `gemini_api_key` só para ele, healthcheck por heartbeat substituindo o HEALTHCHECK da imagem, que consulta a porta 8000; limite 0,5 CPU / 256 MB; `stop_grace_period`).
- `justfile`: `just dev` sobe também o worker (`dev-worker`).
- `.env.example`: `GEMINI_API_KEY` (segredo; produção em `/run/secrets/gemini_api_key`), `LLM_MODEL`, `LLM_INPUT_USD_PER_MTOK`, `LLM_OUTPUT_USD_PER_MTOK`, `LLM_TIMEOUT_SECONDS` (60), `LLM_TEMPERATURE` (0.4), `LLM_THINKING_LEVEL` (opcional; vazio não envia), `WORKER_POLL_SECONDS` (5), `ENRICHMENT_RETRY_BASE_SECONDS` (2; testes usam 0).
- Runbook (`deploy/README.md`): configuração do Gemini (faturamento, pré-pagamento, chave, segredo na VPS).
- ADR 0014 (fila no Postgres + serviço worker), ADR 0015 (Gemini). Overview §9.2, §11.2, §15 (q4, q5 resolvidas). Plano de entregas.

## 4. Interfaces

Todas sob `/api/v1`, com `CurrentUser`; as que alteram estado passam por `verify_origin`.

| Endpoint | Entrada | Saída | Erros |
|---|---|---|---|
| `GET /terms` (alterado) | + `status=all\|ready\|processing\|failed\|unrecognized\|merge_pending` | Itens com `status`, `term_type`, `main_translation`, `merge_pending`; resposta com `daily_limit_reached` e `failed_count` (do usuário, independente do filtro) | 422 (`status` inválido) |
| `GET /terms/{id}` (alterado) | | + `status`, `enrichment` (payload, `edited_by_user`, `canonical_form`) ou nulo, `sentences[]`, `occurrences[].sense_index`, `merge_proposal {id, text, target_edited}`, `new_context_pending`, `spelling_corrected_from`, `text_confirmed` | 404 |
| `PATCH /terms/{id}/enrichment` | `senses[{index, definition_en?, translation_pt?}]`, `ipa?`, `term_type?`, `register?` | Detalhe | 404; 409 `no_enrichment`; 422 (seção 2.8.1) |
| `POST /terms/{id}/reprocess` | | Detalhe | 404; 409 `term_processing`; 409 `daily_limit_reached {spent, limit}` |
| `POST /terms/reprocess-failed` | | `{requeued: n}` | 409 `daily_limit_reached` |
| `POST /terms/{id}/merge` | `{target_id, target_text}` | Detalhe do sobrevivente | 404; 409 `merge_stale`; 422 `notes_overflow` |
| `POST /terms/{id}/merge/dismiss` | | Detalhe | 404; 409 `no_merge_proposal` |
| `POST /terms/{id}/sentences` | `{text, translation_pt?}` | Frase | 404; 409 `no_enrichment`; 422 |
| `PATCH /terms/{id}/sentences/{sid}` | `{text, translation_pt?}` | Frase | 404; 409 `sentence_not_editable`; 422 |
| `DELETE /terms/{id}/sentences/{sid}` | | 204 | 404 |
| `GET /settings` | | `{cefr_level, interests, daily_cost_limit_usd, spent_today_usd, avg_cost_per_term_usd\|null}` | |
| `PUT /settings` | `{cefr_level, interests, daily_cost_limit_usd}` | Igual ao `GET` | 422 `invalid_cefr`, `too_long`, `invalid_cost_limit` |

Telas:

- **Lista:** filtro de status; selos Processando, Falhou, Não reconhecido, Fusão pendente; tipo e tradução; aviso de limite atingido; botão "Reprocessar com falha".
- **Detalhe:** "Processando…"/"Reprocessando…" junto ao conteúdo anterior; sentidos com tradução revelada ao toque; IPA, registro, CEFR, frequência, formas, colocações, sinônimos, antônimos, confusões; frases (IA, próprias, de contexto) com tradução revelada; avisos (fusão, contexto novo, não reconhecido, corrigido de *X*, falha); "Forma base: *X*" quando o texto foi confirmado e difere do lema; edição do enriquecimento; reprocessamento com confirmação.
- **Configurações:** formulário, gasto de hoje, custo médio.
- **Atualização automática:** `refetchInterval` de 3 s enquanto houver termo `pending`/`enriching` na tela.

## 5. Gestão de Estado

- Estado em `terms.status`; a fila é `status='pending' ORDER BY queued_at, id`.
- **Reserva (`claim_next`):** transação curta com `UPDATE … SET status='enriching', processing_id=:new WHERE id = (SELECT … FOR UPDATE SKIP LOCKED LIMIT 1)`, ignorando usuários com limite do dia atingido; commit. **A chamada ao LLM roda fora de transação**, sem trava de linha: captura e edição nunca esperam a IA (captura < 300 ms).
- **Aplicar resultado:** nova transação com `SELECT … FOR UPDATE`, conferindo o `processing_id`. Termo sumiu → resultado descartado.
- **Queda do worker:** na partida, termos `enriching` voltam para `pending` com o `queued_at` original (um único worker).

| Gatilho | Estado atual | Efeito |
|---|---|---|
| Automático (ocorrência, edição de texto) | `pending` | Nada; mantém a posição (RN-010, RN-013) |
| Qualquer um | `enriching` | `reprocess_requested = true` |
| Automático | `ready` com `edited_by_user` | `new_context_pending = true`; continua `ready` (RN-011) |
| Automático | `ready` sem edições, `failed`, `unrecognized` | `pending`, `queued_at = now` |
| Manual, "reprocessar todos", fusão | `ready`, `failed`, `unrecognized` | `pending`, `queued_at = now` (fusão passa por cima do RN-011) |

Ao fim do processamento, com `reprocess_requested` ligado, o termo volta para `pending` (`queued_at = now`) em vez de ficar `ready`/`failed`.

Concorrência:

- Edição do enriquecimento durante o reprocessamento: permitida; o resultado novo sobrescreve.
- Fusão: trava os dois termos em ordem de `id` (`FOR UPDATE`).
- Lema aplicado enquanto outro termo ganha o mesmo texto: violação de unicidade capturada em savepoint e tratada como colisão (proposta de fusão).

## 6. Lógica de Negócio

### 6.1 `run_processing(term)` (RF-002, RN-008, RN-009, RN-014)

```
req = build_prompt(term.text, ocorrências com frase (numeradas), settings do usuário)
transient_attempts = 0; repaired = False; history = []
loop:
  if spent_today(user) >= limit: devolve o termo para pending (mesmo queued_at) e retorna
  try: res = llm.generate_json(...); log(sucesso, tokens, custo)
  except LLMTransientError: log(erro); transient_attempts += 1
        if transient_attempts >= 3: return mark_failed
        sleep(base * 2**(transient_attempts-1)); continue
  except LLMConfigError: log(erro); return mark_failed
  try: result = validate(res.text, req); return apply_result(result)
  except ValidationError as e:
        if repaired: return mark_failed
        repaired = True; history += [res.text, e.message]; operation = enrich_term_repair
```

### 6.2 `apply_result` (RN-003, RN-005–RN-007, RN-012, RF-012)

```
if not result.recognized:
    exclui o enriquecimento e as frases da IA; sense_index = null; merge_target = null; status = unrecognized
else:
    canon = normalize_term(result.canonical_form)
    merge_target = null
    if canon != term.normalized_text and not term.text_confirmed:
        other = termo do mesmo usuário com normalized_text = canon
        if other: merge_target = other.id                        # RN-006
        else: (se correção de grafia) spelling_corrected_from = term.text
              term.text = display_text(canonical); normalized_text = canon   # RN-005
    upsert do enriquecimento (payload, provider, model, prompt_version, edited_by_user = false)
    term.term_type = payload.term_type
    troca as frases ai_generated pelas novas (user_written ficam)  # RN-012
    sense_index de cada ocorrência enviada (excluídas no meio do caminho: ignoradas; novas: nulas)
    new_context_pending = false; status = ready
marca processing_outcome nas chamadas do processing_id; processing_id = null
if reprocess_requested: status = pending; queued_at = now; reprocess_requested = false
```

`mark_failed`: `status = failed`, enriquecimento anterior preservado, `processing_outcome = failed`, mesmo tratamento de `reprocess_requested`.

### 6.3 Gasto e custo (RN-014, RN-016, RF-018)

- Início do dia: meia-noite em `America/Sao_Paulo`, convertida para UTC.
- Gasto do dia: `Σ estimated_cost_usd` das chamadas do usuário com `created_at >=` esse início.
- Custo da chamada: `in × preço_in / 1e6 + out × preço_out / 1e6` em `Decimal`; sem tokens, zero.
- Custo médio: `Σ custo / COUNT(DISTINCT processing_id)` das chamadas com `processing_outcome` em (`ready`, `unrecognized`) nos últimos 30 dias.
- Retomada no dia seguinte: automática (o worker recalcula o gasto a cada consulta à fila).

### 6.4 Fusão (RF-010, RF-011)

```
merge_terms(absorvido, target_id, target_text):
  trava os dois termos; se absorvido.merge_target_id != target_id, ou alvo sumiu, ou alvo.text != target_text → merge_stale
  alvo.notes = append_notes(alvo.notes, absorvido.notes)       # notes_overflow → 422, nada muda
  ocorrências e frases user_written mudam de term_id (sense_index = null)
  exclui o absorvido; request_processing(alvo, reason=merge); commit
```

Manter separados: `merge_target_id = null`, `text_confirmed = true`.

## 7. Tarefas de Implementação

Ordem: fases A → B → C → D → E. As tarefas operacionais T-020 (configurar o Gemini) e T-021 (produção) dependem do usuário: a T-020 acontece antes da checagem manual do lote 3 e, obrigatoriamente, antes do merge (o segredo `gemini_api_key` precisa existir na VPS, senão o `docker compose up` falha).

Em todas as tarefas: `just lint`, `just typecheck` e os testes relevantes passam; tarefas que mudam rotas ou schemas da API terminam com `just gen-client`. Nenhum teste automatizado chama o Gemini: o processamento usa o `FakeLLMProvider` e o adapter é testado com o cliente do SDK simulado.

### 7.1 Lotes de desenvolvimento

A E2 vai num único PR (`feat/F-02-term-enrichment`). Cada lote termina com `just lint`, `just typecheck` e `just test` verdes e um commit aprovado pelo usuário.

| Lote | Tarefas | Entrega | Motivo do agrupamento |
|---|---|---|---|
| 1 | T-001, T-002, T-003 | Domínio do enriquecimento e migração `0003` | Lógica pura e schema; testes unit e integration |
| 2 | T-004, T-005, T-006 | Port/adapter do LLM, prompt, gasto e configurações | Peças que o processamento consome |
| 3 | T-007, T-008, T-009 | Gatilhos, processamento e worker | Fecha o ciclo no backend; termina com a checagem manual real (exige T-020) |
| 4 | T-010, T-011, T-012, T-013 | API completa; `just gen-client` | Fecha o contrato antes do frontend |
| 5 | T-014, T-015 | Lista e detalhe (exibição) | Primeira fatia visível |
| 6 | T-016, T-017 | Ações no detalhe e configurações | Completa as telas |
| 7 | T-018, T-019 | Compose, runbook e documentação | Preparação do deploy |
| — | T-020 | Gemini configurado (operacional) | Antes da checagem do lote 3 e antes do merge |
| — | T-021 | Produção (operacional) | Após o merge |

### Fase A — Domínio e persistência

#### T-001 — Domínio: schema da resposta da IA e validação cruzada

- **O que**: em `domain/enrichment.py`: enums `Register`, `CefrLevel`, `Frequency`, `SentenceOrigin` (`ai_generated`, `user_written`), `LLMOperation` (`enrich_term`, `enrich_term_repair`); modelo Pydantic `EnrichmentResult` (seção 2.7) com `extra="forbid"`; `enrichment_json_schema()` (o schema enviado ao provedor: campos de conteúdo opcionais, `minItems`/`maxItems`, enums); `EnrichmentRequest` (texto do termo + números das ocorrências com frase); `validate_result(raw_json, request) -> EnrichmentResult` que levanta `EnrichmentValidationError(message)` com mensagem em inglês legível pela IA, cobrindo: JSON inválido, erro de schema Pydantic (incluindo limites de tamanho, que o provedor não garante), campos obrigatórios quando `recognized`, `canonical_form` com normalização vazia, RN-001/RN-002 (1–5 sentidos `is_common`; sentido não comum só se usado por alguma ocorrência), RN-003 (cada ocorrência com frase aparece exatamente uma vez, número existente, sentido existente; nenhuma ocorrência a mais), frases de exemplo (3–5; cada uma contém ao menos uma palavra do lema ou de uma forma flexionada, comparação por palavras normalizadas). `EnrichmentPayload`: o subconjunto gravado em `term_enrichments.payload` (sem `recognized`, `is_spelling_correction`, `occurrence_senses`, `example_sentences`). Em `domain/terms.py`: `TermStatus.UNRECOGNIZED`.
- **Onde**: `backend/app/domain/enrichment.py`, `backend/app/domain/terms.py`, `backend/tests/unit/test_enrichment_domain.py`.
- **Dependências**: —
- **Critério de aceite**: toda resposta fora da seção 2.7 é rejeitada com mensagem específica (RN-008); RN-001–RN-004 verificadas; resposta `recognized=false` sem `canonical_form` é válida sem os demais campos (RF-012).
- **Testes**: unitários — resposta completa válida; `recognized=false` mínima; `recognized=false` com `canonical_form` (tratada como reconhecida com correção); JSON malformado; campo extra; definição com 301 caracteres; 0 e 6 sentidos comuns; sentido não comum sem ocorrência que o use; sentido não comum usado → aceito além dos 5; ocorrência faltando, duplicada, inexistente, apontando para sentido inexistente; resposta sem ocorrências quando o pedido não tem frase; 2 e 6 frases; frase sem o termo → rejeitada; *give it up* aceita para `give up`; frase com forma flexionada (`gave`) aceita; `canonical_form` só com pontuação; enums inválidos; `enrichment_json_schema()` contém os enums e `maxItems` esperados.
- **Complexidade**: Alta.

#### T-002 — Domínio: texto, gatilhos, custo e dia

- **O que**: em `domain/enrichment.py`:
  - `decide_text(current_normalized, text_confirmed, canonical, is_spelling_correction, colliding_term_id) -> TextDecision` (`keep` | `apply(display, normalized, corrected_from?)` | `propose_merge(target_id)`) — RN-005–RN-007, seção 6.2;
  - `TriggerReason` (`new_occurrence`, `text_edited`, `merge`, `manual`, `reprocess_failed`) e `trigger_effect(status, has_manual_edits, reason) -> TriggerEffect` (`none` | `flag_reprocess_requested` | `flag_new_context` | `enqueue`) — tabela da seção 5;
  - `estimate_cost(input_tokens, output_tokens, price_in, price_out) -> Decimal` — RN-016;
  - `day_start_utc(now_utc) -> datetime` com `ZoneInfo("America/Sao_Paulo")` — RN-014.
- **Onde**: `backend/app/domain/enrichment.py`, `backend/tests/unit/test_enrichment_domain.py`.
- **Dependências**: T-001.
- **Critério de aceite**: cada linha da tabela de gatilhos da seção 5 e cada ramo da seção 6.2 têm teste; custo sem tokens é zero.
- **Testes**: unitários — `decide_text`: lema igual ao atual → `keep`; lema diferente → `apply`; correção de grafia → `apply` com `corrected_from`; colisão → `propose_merge`; texto confirmado → `keep` mesmo com lema diferente e com colisão. `trigger_effect`: parametrizado por (status × edições × motivo), incluindo `pending` → `none`, `enriching` → `flag_reprocess_requested`, `ready` editado + automático → `flag_new_context`, `ready` editado + `merge`/`manual` → `enqueue`, `unrecognized` + `text_edited`/`new_occurrence`/`manual` → `enqueue`, `failed` + `reprocess_failed` → `enqueue`. `estimate_cost`: valores conhecidos (1500/1500 tokens a 0,10/0,40 → 0,00075), `None` → 0, precisão `Decimal`. `day_start_utc`: 02:59 UTC → dia anterior em Brasília; 03:00 UTC → mesmo dia.
- **Complexidade**: Média.

#### T-003 — Modelos ORM e migração `0003_enrichment`

- **O que**: novas colunas em `Term` e `Occurrence` (seções 2.1 e 2.3); modelos `TermEnrichment`, `ExampleSentence`, `UserSettings`, `ProviderCallLog` (seções 2.2, 2.4–2.6), exportados em `models/__init__.py`; migração gerada por `just migration "enrichment"`, renomeada para `0003_enrichment.py` (`revision="0003"`, `down_revision="0002"`) e revisada à mão: `CHECK` de `status` com `unrecognized`, `CHECK`s de `origin`, `operation`, `cefr_level`, `daily_cost_limit_usd` (0–10), `processing_outcome`; índice parcial `ix_terms_queue (queued_at, id) WHERE status = 'pending'`; índice `(user_id, created_at)` em `provider_call_logs`; `ON DELETE` conforme a seção 2; `UPDATE terms SET queued_at = created_at WHERE status = 'pending'`; `downgrade` reverte (termos `unrecognized` viram `failed` antes de restaurar o `CHECK`). Dependência `tzdata` no `pyproject.toml`.
- **Onde**: `backend/app/adapters/db/models/{term,occurrence,term_enrichment,example_sentence,user_settings,provider_call_log,__init__}.py`, `backend/migrations/versions/0003_enrichment.py`, `backend/pyproject.toml`, `backend/tests/integration/test_enrichment_schema.py`.
- **Dependências**: T-001 (enums nos `CHECK`s).
- **Critério de aceite**: `just migrate` aplica; o teste existente de downgrade até `base` e upgrade até `head` passa; backlog `pending` da E1 recebe `queued_at` na ordem de criação (RF-001, RN-013).
- **Testes**: integração — `term_enrichments.term_id` único; excluir termo remove enriquecimento e frases; excluir o termo alvo zera `merge_target_id` do outro (RN-006); excluir termo mantém o registro de chamada com `term_id` nulo (RN-014); `CHECK`s rejeitam valores inválidos (status, origem, CEFR, limite 10,01 e negativo); migração do backlog: termos `pending` criados em ordem recebem `queued_at = created_at`, termos em outro estado ficam com nulo (teste via `alembic` com dados inseridos entre `0002` e `0003`).
- **Complexidade**: Média.

### Fase B — Provedor e processamento

#### T-004 — Port do LLM, adapter do Gemini, fake e configuração

- **O que**:
  - `ports/llm.py`: `LLMResult(text, input_tokens, output_tokens, latency_ms)`, `LLMTransientError`, `LLMConfigError` (ambos com `code` e `message`), `LLMProvider` (Protocol) com `provider: str`, `model: str` e `async generate_json(system, user, json_schema, history) -> LLMResult`; `history` são pares (resposta anterior, mensagem de erro) da chamada de correção.
  - `adapters/llm/gemini.py`: `GeminiProvider` com `genai.Client(api_key, http_options=HttpOptions(timeout=..., retry_options=...))`; `client.aio.models.generate_content` com `system_instruction`, `response_mime_type="application/json"`, `response_json_schema`, `temperature`, `thinking_config` só quando `LLM_THINKING_LEVEL` estiver definido; `history` vira turnos `model`/`user`; tokens: entrada = `prompt_token_count`, saída = `candidates_token_count + thoughts_token_count`; latência medida com `time.perf_counter`. Classificação: `APIError.code` 429 e ≥ 500, timeout e erro de conexão → `LLMTransientError`; 400, 401, 403, 404 → `LLMConfigError`; resposta sem texto (bloqueio de segurança) → `LLMTransientError` com tokens preservados. Sem chave configurada → `LLMConfigError("missing_api_key")` na chamada, sem quebrar a partida. **Verificar na documentação atual**: unidade de `HttpOptions.timeout` e como desligar as retentativas internas do SDK (as retentativas são do processamento, RN-009).
  - `tests/fakes/llm.py`: `FakeLLMProvider(script)` com uma fila de respostas (`LLMResult` ou exceção), registro das chamadas recebidas (`calls`) e um `on_call` opcional (para simular exclusão/gatilho durante a chamada).
  - `core/config.py`: `gemini_api_key: SecretStr | None` (lida de `GEMINI_API_KEY` ou de `/run/secrets/gemini_api_key`, no padrão existente de segredos), `llm_model`, `llm_input_usd_per_mtok`, `llm_output_usd_per_mtok` (`Decimal`), `llm_timeout_seconds` (60), `llm_temperature` (0.4), `llm_thinking_level` (opcional), `worker_poll_seconds` (5), `enrichment_retry_base_seconds` (2), `worker_heartbeat_path` (`/tmp/worker-heartbeat`). `core/container.py`: fábrica `get_llm_provider(settings)`. `.env.example` atualizado (seção 3.4). Dependência `google-genai`.
- **Onde**: arquivos citados, `backend/tests/unit/test_gemini_provider.py`, `backend/tests/unit/test_config.py` (se existir; senão no novo arquivo).
- **Dependências**: —
- **Critério de aceite**: o adapter cumpre o port; erros classificados conforme RN-009; tokens e latência preenchidos; nenhuma chamada de rede nos testes.
- **Testes**: unitários com o `client.aio.models.generate_content` substituído por um `AsyncMock` — monta `system_instruction`, schema, temperatura e histórico corretamente; `thinking_config` ausente quando o nível está vazio; soma de tokens de raciocínio na saída; `usage_metadata` ausente → tokens `None`; `APIError` 429/500/503 → transitório; 400/401/403/404 → configuração; timeout → transitório; texto vazio → transitório; sem chave → `LLMConfigError`. Config: preços lidos como `Decimal`; chave lida do arquivo de segredo.
- **Complexidade**: Média.

#### T-005 — Prompt versionado

- **O que**: `application/enrichment/prompts/enrich_term_v1.md` (instruções em inglês: papel, regras de RN-001–RN-005 e seção 2.7, inglês simples compatível com o nível, tradução de apoio em pt-BR, IPA americano, falsos cognatos com o português, temas dos interesses nas frases, `recognized=false` só quando não há termo nem correção plausível) e `application/enrichment/prompt.py`: `PROMPT_VERSION = "enrich_term.v1"`, `build_prompt(term_text, occurrences, settings) -> (system, user, EnrichmentRequest)`. Só ocorrências com frase entram, numeradas a partir de 1 na ordem de `captured_at`, com a forma original (`original_text`) e a frase. Interesses vazios são omitidos.
- **Onde**: arquivos citados, `backend/tests/unit/test_enrichment_prompt.py`.
- **Dependências**: T-001.
- **Critério de aceite**: RF-002 e RF-019: o prompt leva texto, frases, nível e interesses vigentes.
- **Testes**: unitários — numeração e ordem das ocorrências; ocorrência sem frase não aparece e não entra no `EnrichmentRequest`; nível e interesses presentes; interesses vazios omitidos; o arquivo `.md` é carregado (empacotado com o pacote).
- **Complexidade**: Baixa.

#### T-006 — Gasto e configurações (casos de uso)

- **O que**: `application/enrichment/budget.py`: `spent_today(session, user_id, now)`, `daily_limit(session, user_id)`, `limit_reached(session, user_id, now) -> bool` (gasto ≥ limite; limite zero → sempre atingido), `avg_cost_per_term(session, user_id, now) -> Decimal | None` (seção 6.3). `application/enrichment/settings.py`: `get_settings(session, user_id)` (padrões `B1`, vazio, 0,50 sem linha) e `update_settings(...)` com upsert e validação: `cefr_level` em A1–C2 (`invalid_cefr`), interesses ≤ 500 após `strip` (`too_long`, vazio → nulo), limite entre 0 e 10 com até 2 casas (`invalid_cost_limit`). Códigos de erro em `application/enrichment/errors.py`.
- **Onde**: arquivos citados, `backend/tests/integration/test_enrichment_budget.py`.
- **Dependências**: T-002, T-003.
- **Critério de aceite**: RN-014 (gasto do dia com falhas incluídas, dia de Brasília), RN-015 (limite abaixo do gasto → atingido), RN-016, RF-018, RF-017.
- **Testes**: integração com `FakeClock` — chamadas antes e depois da meia-noite de Brasília; chamada com erro e custo zero conta; chamada de outro usuário não conta (RN-017); limite 0 → atingido sem gasto; limite reduzido abaixo do gasto → atingido; custo médio: dois processamentos `ready` (um com retentativa) → média inclui a retentativa; processamento `failed` e chamadas com mais de 30 dias excluídos; sem processamentos → `None`. Configurações: leitura sem linha devolve padrões; upsert cria e depois atualiza; cada validação.
- **Complexidade**: Média.

#### T-007 — Gatilhos de reprocessamento

- **O que**: `application/enrichment/triggers.py`: `request_processing(session, term, reason, now)` aplica `trigger_effect` (T-002) no termo já travado pelo chamador: `enqueue` → `status=pending`, `queued_at=now`; `flag_reprocess_requested`; `flag_new_context`. Alterações: `capture.py` e `bulk_import.py` — termo novo recebe `queued_at=now` (lote: todos com o mesmo `now`, desempate por `id`); termo existente que ganha ocorrência chama `request_processing(new_occurrence)` uma vez por termo, por lote. `update_term.py` — texto alterado: se o status não é `unrecognized`, `text_confirmed=true`; limpa `spelling_corrected_from` e `merge_target_id`; chama `request_processing(text_edited)`. Mudar só as notas não dispara nada. `update_occurrence.py` e `delete_occurrence.py` não disparam (RN-003).
- **Onde**: arquivos citados, `backend/tests/api/test_enrichment_triggers.py`.
- **Dependências**: T-002, T-003.
- **Critério de aceite**: RF-001, RF-003, RN-007, RN-010, RN-011, RN-013 e a linha "nova ocorrência" do RF-012; captura continua sem chamar a IA.
- **Testes**: API (pelos endpoints da E1, ajustando o estado via factory) — captura nova → `pending` com `queued_at`; recaptura de termo `ready` sem edições → `pending` com `queued_at` novo; de termo `ready` editado → continua `ready`, `new_context_pending=true`; de termo `enriching` → `reprocess_requested=true`, status inalterado; de termo `pending` → `queued_at` inalterado; de termo `failed`/`unrecognized` → `pending`; lote com 50 linhas do mesmo termo existente → um único efeito; editar texto de `ready` → `text_confirmed=true`, `spelling_corrected_from` nulo, `pending`; editar texto de `unrecognized` → `pending`, `text_confirmed=false`; editar só notas → nada muda; editar/excluir ocorrência → nada muda.
- **Complexidade**: Alta.

#### T-008 — Processamento

- **O que**: `application/enrichment/process.py` (seções 5, 6.1 e 6.2):
  - `claim_next(session_factory, now) -> ClaimedTerm | None`: transação curta, `SELECT … WHERE status='pending' AND <limite do usuário não atingido> ORDER BY queued_at, id FOR UPDATE SKIP LOCKED LIMIT 1`, marca `enriching` + `processing_id` novo, commit. Devolve o snapshot necessário (id, user_id, texto, ocorrências, configurações).
  - `run_processing(claimed, llm, clock, settings)`: laço da seção 6.1; cada chamada gravada em `provider_call_logs` numa transação própria (sobrevive a qualquer desfecho); entre tentativas, `asyncio.sleep(base * 2**(n-1))`; checagem do limite antes de cada chamada (limite atingido → `release_to_queue`: `status=pending`, mesmo `queued_at`, `processing_id=null`, sem `processing_outcome`).
  - `apply_result`: transação com `SELECT … FOR UPDATE` do termo; termo inexistente ou `processing_id` diferente → descarta. Aplica a seção 6.2: `decide_text`; aplicação do lema dentro de `begin_nested()` — `IntegrityError` de unicidade vira proposta de fusão; `spelling_corrected_from` só é sobrescrito quando há nova correção (reprocessamento sem correção preserva o valor); upsert de `term_enrichments` com `provider`, `model`, `prompt_version`, `edited_by_user=false`; troca das frases `ai_generated` (posições 0..n); `sense_index` das ocorrências enviadas que ainda existem; `processing_outcome` nas chamadas do `processing_id`; tratamento de `reprocess_requested`.
  - `mark_failed`: mesma trava e conferência; `status=failed`, enriquecimento preservado; log estruturado do erro (credencial inválida aparece no log).
- **Onde**: `backend/app/application/enrichment/process.py`, `backend/tests/integration/test_enrichment_process.py`.
- **Dependências**: T-002, T-003, T-004, T-005, T-006, T-007.
- **Critério de aceite**: RF-002, RF-009 (abertura da proposta), RF-012, RF-020, RN-003, RN-005–RN-010, RN-012, RN-014, RN-016; cada linha das tabelas de transição (seção 5) e os edge cases de processamento (seção 8.2) cobertos.
- **Testes**: integração com `FakeLLMProvider` e `FakeClock` (base de espera 0) —
  - sucesso: `ready`, payload gravado com provider/model/prompt_version, `term_type` copiado, 3–5 frases `ai_generated`, `sense_index` por ocorrência, ocorrência sem frase com `sense_index` nulo, registro com tokens, custo e `processing_outcome=ready`;
  - lema `gave up` → texto `give up`, ocorrência mantém `original_text`; correção `recieve` → `receive` com `spelling_corrected_from`; colisão com termo existente → texto mantido, `merge_target_id` preenchido; colisão simulada por `IntegrityError` (outro termo criado durante a chamada via `on_call`) → proposta; texto confirmado → texto mantido sem proposta;
  - reprocessamento: frases `user_written` preservadas, `ai_generated` trocadas (inclusive as excluídas), `edited_by_user=false`, `new_context_pending=false`, proposta reavaliada (some se não houver mais colisão);
  - não reconhecido: `unrecognized`, enriquecimento e frases da IA excluídos, `sense_index` nulos, proposta descartada;
  - resposta inválida → chamada de correção com `history` e operação `enrich_term_repair` → sucesso; duas inválidas → `failed` com enriquecimento anterior preservado;
  - transitório 2× e sucesso → `ready` com 3 registros; 3× → `failed`; erro de configuração → `failed` após 1 chamada;
  - limite atingido antes da primeira chamada (`claim_next` não pega o termo); atingido entre tentativas → volta para `pending` com o mesmo `queued_at`; chamada que ultrapassa o limite é aceita;
  - termo excluído durante a chamada → nada é recriado; `reprocess_requested` ligado durante a chamada → termina em `pending` com `queued_at` novo;
  - ordem da fila: `queued_at` e desempate por `id`; usuário com limite atingido não bloqueia outro usuário;
  - `SKIP LOCKED`: duas sessões independentes chamando `claim_next` pegam termos diferentes (commits reais e limpeza no fim, como em `test_terms_concurrency.py`).
- **Complexidade**: Alta.

#### T-009 — Worker

- **O que**: `app/workers/__main__.py` (configura logging, monta o container, roda `asyncio.run(run_worker(...))`) e `app/workers/enrichment.py`: na partida, `UPDATE terms SET status='pending', processing_id=null WHERE status='enriching'` (mantém `queued_at`); laço: `claim_next` → `run_processing`; sem item → espera `worker_poll_seconds`; toca o arquivo de heartbeat a cada volta; `SIGTERM`/`SIGINT` ligam um `asyncio.Event` que interrompe a espera e encerra após o termo em curso (o `stop_grace_period` cobre uma chamada de até 60 s). Erro inesperado num termo: log com stack, `mark_failed` e o laço segue. `justfile`: receita `dev-worker` (`uv run python -m app.workers`) incluída no `just dev`.
- **Onde**: `backend/app/workers/{__init__,__main__,enrichment}.py`, `justfile`, `backend/tests/integration/test_enrichment_worker.py`.
- **Dependências**: T-008.
- **Critério de aceite**: RF-001 (backlog processado sem ação do usuário), RN-013 (ordem), RN-014 (retomada no dia seguinte sem intervenção), recuperação após queda; **checagem manual** (requer T-020): `just dev` com a chave real processa ~10 termos reais variados (palavra, phrasal verb, idiom, `gave up`, `recieve`, `asdf`, termo com frase de contexto) sem `400 INVALID_ARGUMENT`; anotar custo e latência médios no PR.
- **Testes**: integração — partida devolve `enriching` para `pending` com o `queued_at` original; uma volta processa um termo e toca o heartbeat; fila vazia espera e sai ao sinal de parada; exceção inesperada no processamento marca `failed` e não derruba o laço; virada do dia (avanço do `FakeClock`) libera termos parados pelo limite.
- **Complexidade**: Média.

### Fase C — API

Formato de erro existente: `ErrorResponse{detail{code, field?, max?, ...}}` (`api/v1/errors.py`). Novos códigos: `no_enrichment`, `term_processing`, `daily_limit_reached` (com `spent` e `limit`), `merge_stale`, `no_merge_proposal`, `sentence_not_editable`, `invalid_cefr`, `invalid_cost_limit`, `sentence_required`. Todas as rotas exigem `CurrentUser`; as que alteram estado passam por `verify_origin`; recurso de outro usuário → 404 (RN-017).

#### T-010 — Lista e detalhe com enriquecimento

- **O que**: `list_terms.py`: parâmetro `status` (`all`, `ready`, `processing` = `pending`+`enriching`, `failed`, `unrecognized`, `merge_pending` = `ready` com `merge_target_id`), combinado com busca, ordenação e paginação da E1; itens com `status`, `term_type`, `main_translation` (primeiro sentido do payload; nulo sem enriquecimento), `merge_pending`; página com `daily_limit_reached` e `failed_count` (do usuário, independente do filtro). `get_term.py`: `status`, `enrichment` (`payload`, `edited_by_user`, `canonical_form`) ou nulo, `sentences[]` (`id`, `text`, `translation_pt`, `origin`, ordenadas: IA por `position`, depois próprias por `created_at`), `occurrences[].sense_index`, `merge_proposal {id, text, target_edited}` ou nulo, `new_context_pending`, `spelling_corrected_from`, `text_confirmed`. Schemas em `api/v1/schemas/terms.py`; `just gen-client`.
- **Onde**: `backend/app/application/terms/{list_terms,get_term}.py`, `backend/app/api/v1/{terms.py,schemas/terms.py}`, `backend/tests/api/test_terms_list.py`, `backend/tests/api/test_terms_detail.py`.
- **Dependências**: T-003, T-006.
- **Critério de aceite**: RF-006 (dados), RF-013, RF-014, RF-015, campos para RF-016; RN-017.
- **Testes**: API — cada valor de `status` filtra corretamente e combina com busca e ordenação; `main_translation` e `term_type` em termo `ready`, nulos em `pending`; `merge_pending` verdadeiro e falso; `failed_count` não muda com o filtro; `daily_limit_reached` com gasto acima e abaixo; `status` inválido → 422; detalhe de termo `ready` completo; detalhe de termo `pending` sem enriquecimento; termo `pending` reprocessando com enriquecimento anterior; `merge_proposal` com `target_edited`; proposta some quando o alvo é excluído; dados de outro usuário invisíveis.
- **Complexidade**: Média.

#### T-011 — Edição do enriquecimento e frases

- **O que**: `application/enrichment/edit.py`: `edit_enrichment(term_id, patch)` — exige enriquecimento existente (`no_enrichment`); `senses[{index, definition_en?, translation_pt?}]` com índice existente (`invalid_sense`), definição 1–300 e tradução 1–200 após `strip` (`too_long`/`field_required` com `field` e `max`), `ipa` ≤ 200 (vazio permitido), `term_type` e `register` nos enums; grava no payload, copia `term_type` para o termo, `edited_by_user=true`. `application/enrichment/sentences.py`: adicionar (`user_written`, texto 1–300 após `strip`, tradução ≤ 300; exige enriquecimento), editar (só `user_written`, senão `sentence_not_editable`), excluir (qualquer origem). Edição e frases são permitidas em qualquer status com enriquecimento, inclusive durante o reprocessamento (seção 1.2). Rotas `PATCH /terms/{id}/enrichment`, `POST /terms/{id}/sentences`, `PATCH|DELETE /terms/{id}/sentences/{sid}`; `just gen-client`.
- **Onde**: arquivos citados, `backend/app/api/v1/enrichment.py`, `backend/app/api/v1/schemas/enrichment.py`, `backend/app/api/v1/router.py`, `backend/tests/api/test_enrichment_edit.py`.
- **Dependências**: T-010.
- **Critério de aceite**: RF-007, RF-008, validações das seções 2.8.1 e 2.8.2.
- **Testes**: API — edição de cada campo persiste e liga `edited_by_user`; `term_type` editado aparece na lista; cada validação com `code`/`field`/`max`; índice de sentido inexistente → 422; termo sem enriquecimento → 409; adicionar frase própria com e sem tradução; editar e excluir frase própria; editar frase da IA → 409 `sentence_not_editable`; excluir frase da IA; frase de outro termo/usuário → 404; edição durante `enriching` permitida.
- **Complexidade**: Média.

#### T-012 — Reprocessamento e fusão

- **O que**: `application/enrichment/reprocess.py`: `reprocess_term(term_id)` — status `pending`/`enriching` → 409 `term_processing`; limite atingido → 409 `daily_limit_reached {spent, limit}`; senão `request_processing(manual)` (a confirmação de edições é do cliente). `reprocess_failed()` — limite atingido → 409; senão todos os `failed` do usuário → `pending`, `queued_at=now`; devolve `{requeued: n}`. `application/enrichment/merge.py` (seção 6.4): `merge_terms(absorbed_id, target_id, target_text)` em uma transação, travando os dois termos em ordem de `id`; sem proposta → 409 `no_merge_proposal`; proposta diferente, alvo ausente ou texto do alvo diferente → 409 `merge_stale`; `append_notes` estourando → 422 `notes_overflow`; ocorrências e frases `user_written` passam ao alvo (`sense_index` nulo); absorvido excluído; `request_processing(alvo, merge)`. `dismiss_merge(term_id)` — `merge_target_id=null`, `text_confirmed=true`. Rotas `POST /terms/{id}/reprocess`, `POST /terms/reprocess-failed`, `POST /terms/{id}/merge`, `POST /terms/{id}/merge/dismiss`; `just gen-client`.
- **Onde**: arquivos citados, `backend/app/api/v1/enrichment.py` e schemas, `backend/tests/api/test_enrichment_reprocess.py`, `backend/tests/api/test_enrichment_merge.py`.
- **Dependências**: T-006, T-007, T-010.
- **Critério de aceite**: RF-004, RF-005, RF-009 (decisão), RF-010, RF-011, RN-006, RN-007, RN-011 (exceção da fusão), RN-014 (pedidos manuais), RN-017.
- **Testes**: API — reprocessar `ready`, `failed` e `unrecognized` → `pending`; reprocessar `pending`/`enriching` → 409; com limite atingido e com limite zero → 409 com `spent` e `limit`; `reprocess-failed` reenfileira só os `failed` do próprio usuário e devolve a contagem; fusão: ocorrências e frases próprias movidas, notas anexadas, absorvido excluído (404 depois), alvo `pending` mesmo com edições; alvo `enriching` → `reprocess_requested`; texto, origem e `created_at` do alvo inalterados; alvo excluído → `merge_stale`; texto do alvo alterado → `merge_stale`; `target_id` diferente da proposta → `merge_stale`; notas somadas > 2000 → 422 e nada muda; falha no meio (monkeypatch na exclusão) → nada muda; manter separados limpa a proposta e confirma o texto; dismiss sem proposta → 409; termos de outro usuário → 404.
- **Complexidade**: Alta.

#### T-013 — Configurações (`GET`/`PUT /settings`)

- **O que**: `api/v1/settings.py` e `api/v1/schemas/settings.py`: `GET` devolve `{cefr_level, interests, daily_cost_limit_usd, spent_today_usd, avg_cost_per_term_usd|null}`; `PUT` recebe os três campos editáveis e devolve o mesmo formato. Valores monetários como string decimal no JSON (sem perda de precisão). `just gen-client`.
- **Onde**: arquivos citados, `backend/app/api/v1/router.py`, `backend/tests/api/test_settings.py`.
- **Dependências**: T-006.
- **Critério de aceite**: RF-017, RF-018, RN-015 (mudança não reprocessa nada).
- **Testes**: API — `GET` sem linha devolve padrões; `PUT` persiste e `GET` reflete; validações 422; gasto e custo médio coerentes com registros criados por factory; `PUT` não altera status de nenhum termo; isolamento por usuário.
- **Complexidade**: Baixa.

### Fase D — Frontend

Padrões existentes: `$api.useQuery`/`useMutation` direto nos componentes; hooks só com lógica extra; mensagens em `features/terms/error-messages.ts`; testes Vitest + Testing Library + MSW (`src/test/handlers.ts`, `renderWithQuery`); componentes shadcn (Base UI) via `pnpm dlx shadcn@latest add`.

#### T-014 — Lista: status, filtro e atualização automática

- **O que**: `features/enrichment/StatusBadge.tsx` (Processando, Falhou, Não reconhecido, Fusão pendente; nada para `ready` sem proposta); `TermList` mostra tipo e tradução principal, o selo, o aviso "Limite diário atingido; os termos restantes serão processados amanhã." quando `daily_limit_reached` e há termos em processamento, e o botão "Reprocessar com falha" quando `failed_count > 0` (toast com a contagem; erro de limite com a mensagem da seção 2.8.4); `refetchInterval` de 3000 ms enquanto algum item visível estiver `pending`/`enriching`, senão `false`; `TermListToolbar` + `search-params.ts` com o filtro `status` (Todos, Prontos, Processando, Falhou, Não reconhecido, Fusão pendente), validado e combinado com `q` e `sort`. Rótulos do tipo do termo em pt-BR em `features/enrichment/labels.ts`.
- **Onde**: arquivos citados, testes ao lado.
- **Dependências**: T-010, T-012 (rota `reprocess-failed`).
- **Critério de aceite**: RF-005, RF-013, RF-014, RF-015, RF-016 (lista).
- **Testes**: Vitest — selo correto para cada status; tipo e tradução em `ready`; filtro altera a URL e a requisição; `status` inválido na URL volta para `all`; botão de reprocessar aparece só com `failed_count > 0` e chama a rota; aviso de limite; polling ligado com item `pending` e desligado sem (verificando a opção passada ou com timers falsos).
- **Complexidade**: Média.

#### T-015 — Detalhe: exibição do enriquecimento

- **O que**: `features/enrichment/EnrichmentView.tsx` (sentidos em ordem, classe gramatical, definição; tradução oculta até tocar; IPA, registro, CEFR, frequência, formas, colocações, sinônimos, antônimos, confusões); `Reveal` (toque para revelar, acessível por teclado); `ProcessingNotice` ("Processando…" sem enriquecimento; "Reprocessando…" com o conteúdo anterior); `SentenceList` (frases da IA, próprias e "sua frase de contexto", vindas das ocorrências, com tradução revelável); avisos: "Não reconhecemos *X* como um termo em inglês. Corrija o texto ou exclua o termo.", "Corrigido de *X*", "Forma base: *X*" (texto confirmado e diferente do lema), "Há contexto novo. Reprocessar substituirá suas edições.", "Não foi possível enriquecer este termo. Tente reprocessar." (`failed`, com o enriquecimento anterior se houver); `OccurrenceItem` mostra o sentido da ocorrência (`sense_index`); `TermDetail` compõe tudo e usa `refetchInterval` de 3000 ms enquanto `pending`/`enriching`.
- **Onde**: `frontend/src/features/enrichment/*`, `frontend/src/features/terms/{TermDetail,OccurrenceItem}.tsx`, `frontend/src/features/terms/test-data.ts`, testes ao lado.
- **Dependências**: T-010.
- **Critério de aceite**: RF-006, RF-012 (mensagem), RF-016 (detalhe), mensagens de RN-005/RN-007/RN-011.
- **Testes**: Vitest — renderiza todos os campos de um `ready`; tradução oculta até clicar; "Processando…" sem enriquecimento e "Reprocessando…" com; cada aviso aparece só na condição certa; frase de contexto identificada; sentido na ocorrência; ocorrência sem sentido não mostra nada.
- **Complexidade**: Média.

#### T-016 — Detalhe: edição, frases, reprocessamento e fusão

- **O que**: `EnrichmentEditForm` (definição e tradução por sentido, IPA, tipo, registro; `maxLength` nos campos; erros pela `error-messages.ts`); ações em `SentenceList` (adicionar frase própria, editar/excluir própria, excluir da IA); `ReprocessButton` (status `ready`/`failed`/`unrecognized`; confirmação "Reprocessar substituirá suas edições em *X*. Continuar?" quando `edited_by_user`; mensagem de limite); `MergeBanner` ("Já existe *Y*. Fundir os dois?" com link para *Y*; "Fundir" com confirmação, que inclui "*Y* será reprocessado e suas edições nele serão substituídas." quando `target_edited`; "Manter separados"); após fundir, navega para o sobrevivente. Hooks de mutação com invalidação de detalhe e lista em `features/enrichment/useEnrichmentMutations.ts`. Novos códigos em `error-messages.ts` (seção 2.8.4).
- **Onde**: `frontend/src/features/enrichment/*`, `frontend/src/features/terms/error-messages.ts`, testes ao lado.
- **Dependências**: T-011, T-012, T-015.
- **Critério de aceite**: RF-004, RF-007, RF-008, RF-009–RF-011 (interface), mensagens da seção 2.8.4.
- **Testes**: Vitest — edição envia só os campos alterados e mostra erro de validação; adicionar frase vazia bloqueada no cliente e erro do servidor exibido; editar frase da IA não é oferecido; reprocessar com e sem confirmação; erro de limite exibe a mensagem com o valor; fusão com e sem aviso de edições; `merge_stale` e `notes_overflow` exibem a mensagem; manter separados some com o banner.
- **Complexidade**: Média.

#### T-017 — Tela de configurações

- **O que**: rota `routes/_authenticated/settings.tsx`; `features/settings/SettingsForm.tsx` (nível com `Select` A1–C2, interesses com contador de 500, limite em US$ com vírgula ou ponto, gasto "US$ 0,12 de US$ 0,50" e custo médio, ou "—" sem dados); link "Configurações" no `AppShell`.
- **Onde**: arquivos citados, `frontend/src/components/AppShell.tsx` (ou onde estiver), testes ao lado.
- **Dependências**: T-013.
- **Critério de aceite**: RF-017, RF-018, mensagem "Informe um valor entre US$ 0,00 e US$ 10,00.".
- **Testes**: Vitest — carrega valores; salva e mostra confirmação; limite fora da faixa mostra a mensagem; formatação em pt-BR; custo médio nulo mostra "—"; link presente na navegação.
- **Complexidade**: Baixa.

### Fase E — Infra, documentação e produção

#### T-018 — Serviço `worker` em produção e runbook

- **O que**: `deploy/compose.prod.yaml`: serviço `worker` (imagem `api` com a mesma tag, `command: python -m app.workers`, `depends_on: migrate` concluído com sucesso, segredos `postgres_password` e `gemini_api_key` — este só no `worker`, `healthcheck` que falha se o heartbeat tiver mais de 60 s, limites `cpus: "0.5"` e `memory: 256m`, `stop_grace_period: 90s`, sem portas); declaração do segredo `gemini_api_key` (`./secrets/gemini_api_key`). Variáveis do LLM no `.env` de produção (lista no runbook). `deploy/deploy.sh`: após o smoke test da API, espera o `worker` ficar `healthy` (falha do deploy se não ficar em ~60 s). `deploy/README.md`: seção "Gemini" (faturamento, pré-pagamento, criação da chave, segredo, variáveis, troca de modelo e de preço, como pausar: limite zero na tela ou `docker compose stop worker`). Ajustes no `just dev` já feitos na T-009.
- **Onde**: `deploy/compose.prod.yaml`, `deploy/deploy.sh`, `deploy/README.md`.
- **Dependências**: T-009.
- **Critério de aceite**: `docker compose -f deploy/compose.prod.yaml config` válido; worker sobe localmente com a imagem de produção (`docker compose` com `.env` de teste) e fica `healthy`; nenhum segredo em `ARG`/`ENV`; nenhuma porta publicada.
- **Testes**: verificação manual descrita no critério; CI existente continua verde.
- **Complexidade**: Média.

#### T-019 — Documentação

- **O que**: ADR `0014-postgres-queue-and-worker-service.md` (fila = o próprio termo, `SKIP LOCKED`, worker sequencial, polling; alternativas: tabela de jobs, Redis/arq, processamento na API) e ADR `0015-llm-provider-gemini.md` (Gemini pago por uso, modelo mais barato, preços em variáveis de ambiente, sem comparação formal, port para troca futura); índice `docs/adr/README.md`; `AGENTS.md` (tabela de decisões; `workers/` na tabela "onde cada coisa vive"); `docs/project-overview.md` §9.2, §11.2 (schema atualizado: sentidos em lista, formas flexionadas, sem imagem/mnemônica) e §15 (q4 e q5 resolvidas); `docs/delivery-plan.md` (E2 concluída, após T-021); `.env.example` conferido.
- **Onde**: arquivos citados.
- **Dependências**: T-001–T-018.
- **Critério de aceite**: documentação coerente com o implementado; links válidos.
- **Testes**: —
- **Complexidade**: Baixa.

#### T-020 — Configuração do Gemini (operacional, com o usuário)

- **O que**: no Google AI Studio/Cloud: ativar o faturamento do projeto, fazer o pré-pagamento de US$ 5, criar a chave de API restrita à Generative Language API; testar o acesso ao `gemini-2.5-flash-lite` (se negado, usar `gemini-3.1-flash-lite` e ajustar preços e `LLM_THINKING_LEVEL=minimal`) — negado em 2026-12-03; adotado `gemini-3.5-flash-lite` (seção 1.2); gravar a chave no `.env` local; criar `/opt/vocab/deploy/secrets/gemini_api_key` na VPS (dono `deploy`, modo `600`) e as variáveis do LLM em `/opt/vocab/.env`. Confirmar no painel que o plano é o pago (sem uso dos dados para treino).
- **Onde**: fora do repositório (AI Studio, `.env` local, VPS).
- **Dependências**: — (necessária antes da checagem manual da T-009 e antes do merge).
- **Critério de aceite**: uma chamada real responde; modelo e preços definidos; segredo presente na VPS.
- **Testes**: checagem manual da T-009.
- **Complexidade**: Baixa.

#### T-021 — Deploy e validação em produção (operacional)

- **O que**: merge do PR (deploy automático); conferir `worker` `healthy`; acompanhar o backlog da E1 sendo processado; conferir gasto do dia e custo médio na tela de configurações e em `provider_call_logs`; validar os 10 critérios de aceite (seção 1.6) com termos reais; ajustar o limite diário se necessário; marcar a E2 como concluída no plano de entregas (T-019).
- **Onde**: produção.
- **Dependências**: T-001–T-020.
- **Critério de aceite**: critérios de aceite da seção 1.6 verificados em produção.
- **Testes**: verificação manual.
- **Complexidade**: Baixa.

### Grafo de dependências

```
T-001 → T-002 ─┬→ T-006 ─┐
T-001 → T-003 ─┴→ T-007 ─┤
T-001 → T-005 ───────────┤
T-004 ───────────────────┴→ T-008 → T-009 → T-018
T-003, T-006 → T-010 → T-011
T-006, T-007, T-010 → T-012
T-006 → T-013
T-010, T-012 → T-014 ; T-010 → T-015 ; T-011, T-012, T-015 → T-016 ; T-013 → T-017
T-001..T-018 → T-019
T-020 → checagem manual da T-009 ; T-020 → merge → T-021
```

## 8. Matriz de Rastreabilidade

### 8.1 Requisitos → tarefas

| Requisito | Tarefas |
|---|---|
| RF-001 Enfileirar pendentes | T-003 (backfill), T-007, T-008, T-009 |
| RF-002 Enriquecer termo | T-001, T-004, T-005, T-008 |
| RF-003 Reprocessamento automático | T-002, T-007, T-012 (fusão) |
| RF-004 Reprocessamento manual | T-012, T-016 |
| RF-005 Reprocessar todos com falha | T-010 (`failed_count`), T-012, T-014 |
| RF-006 Exibir enriquecimento | T-010, T-015 |
| RF-007 Editar enriquecimento | T-011, T-016 |
| RF-008 Frases de exemplo | T-008 (geração), T-011, T-015, T-016 |
| RF-009 Propor fusão | T-002, T-008, T-010, T-015, T-016 |
| RF-010 Fundir | T-012, T-016 |
| RF-011 Manter separados | T-012, T-016 |
| RF-012 Não reconhecido | T-001, T-007, T-008, T-015 |
| RF-013 Resumo na lista | T-010, T-014 |
| RF-014 Selos | T-010, T-014 |
| RF-015 Filtro | T-010, T-014 |
| RF-016 Atualização automática | T-014, T-015 |
| RF-017 Configurações | T-003, T-006, T-013, T-017 |
| RF-018 Gasto visível | T-006, T-013, T-017 |
| RF-019 Contexto no prompt | T-005, T-008 |
| RF-020 Registro de chamadas | T-003, T-004, T-008 |
| RN-001 Conteúdo independente de contexto | T-001, T-005 |
| RN-002 Sentido fora dos comuns | T-001, T-005 |
| RN-003 Sentido da ocorrência | T-001, T-007, T-008, T-015 |
| RN-004 Formas flexionadas | T-001, T-005, T-015 |
| RN-005 Lema e correção | T-002, T-008, T-015 |
| RN-006 Colisão do lema | T-002, T-003, T-008, T-012 |
| RN-007 Texto confirmado | T-002, T-007, T-008, T-012, T-015 |
| RN-008 Validação da resposta | T-001, T-008 |
| RN-009 Falhas do provedor | T-004, T-008 |
| RN-010 Um processamento por vez | T-002, T-007, T-008 |
| RN-011 Automático com edições | T-002, T-007, T-012, T-015 |
| RN-012 Frases no reprocessamento | T-008 |
| RN-013 Ordem da fila | T-003, T-007, T-008, T-009 |
| RN-014 Limite diário | T-002, T-006, T-008, T-009, T-012, T-014 |
| RN-015 Mudança de configuração | T-006, T-013 |
| RN-016 Custo estimado | T-002, T-004, T-008 |
| RN-017 Isolamento | T-006, T-010–T-013 |

### 8.2 Edge cases → tratamento

| Cenário | Tratamento | Tarefa |
|---|---|---|
| Reprocessamento manual com o limite atingido | 409 `daily_limit_reached {spent, limit}` + mensagem | T-012, T-016 |
| Pendentes com o limite atingido | `claim_next` ignora o usuário; aviso na lista | T-008, T-010, T-014 |
| Provedor indisponível | 3 tentativas com espera crescente → `failed` | T-004, T-008 |
| Resposta inválida | Uma chamada de correção → `failed` | T-001, T-008 |
| Credencial inválida | `LLMConfigError` → `failed` sem retentativa; log | T-004, T-008 |
| Erro de digitação | `decide_text` aplica a correção; "Corrigido de *X*" | T-002, T-008, T-015 |
| Erro de digitação com colisão | Proposta de fusão | T-002, T-008 |
| Texto sem sentido | `unrecognized` + mensagem | T-008, T-015 |
| Termo ambíguo sem contexto | Prompt orienta lema mais provável; edição de texto disponível (E1) | T-005 |
| Nova ocorrência em termo editado | `new_context_pending` + aviso | T-007, T-015 |
| Vários disparos seguidos | `trigger_effect`: `pending` → nada; `enriching` → um extra | T-002, T-007, T-008 |
| Termo excluído durante o processamento | `apply_result` descarta | T-008 |
| Alvo da fusão excluído ou alterado em outra aba | 409 `merge_stale`; proposta reavaliada (alvo excluído zera a proposta; texto alterado: o reprocessamento reavalia) | T-012, T-016 |
| Notas da fusão > 2000 | 422 `notes_overflow`; nada muda | T-012, T-016 |
| Falha no meio da fusão | Transação única | T-012 |
| Edição durante o reprocessamento | Permitida; resultado novo sobrescreve | T-008, T-011 |
| Edição inválida | 422 com `field`/`max` | T-011, T-016 |
| Frase própria inválida | 422 | T-011, T-016 |
| Limite fora da faixa | 422 `invalid_cost_limit` | T-006, T-013, T-017 |
| Backlog grande | `queued_at = created_at`; capturas novas entram no fim | T-003, T-007, T-009 |
| Worker cai no meio de um processamento | Na partida, `enriching` → `pending` | T-009 |
| Lema aplicado colide com termo criado durante a chamada | Savepoint; vira proposta | T-008 |

## 9. Riscos e Pontos de Atenção

- **Acesso ao modelo**: `gemini-2.5-flash-lite` pode estar restrito em conta nova (*"requires prior Gemini 2.5 model usage"*). Plano B: `gemini-3.1-flash-lite` (mais caro; shutdown anunciado para 2027-05-07, substituto `gemini-3.5-flash-lite`). Descoberto na T-020. Confirmado: adotado o `gemini-3.5-flash-lite`.
- **Schema rejeitado pelo provedor**: schemas complexos podem gerar `400 INVALID_ARGUMENT`, o que levaria todos os termos a `failed` (erro de configuração). A checagem manual da T-009 existe para pegar isso antes do merge; se ocorrer, simplificar o schema enviado (a validação Pydantic continua completa).
- **Limites de tamanho não garantidos**: `minLength`/`maxLength` são ignorados pelo Gemini; respostas longas caem na validação e geram a chamada de correção (custo extra). Acompanhar a taxa de `enrich_term_repair` nos registros.
- **Qualidade da IA**: IPA, lema e sentidos podem vir errados. Mitigação: edição manual, reprocessamento, frase de contexto. A validação "frase contém o termo" é tolerante por desenho e não pega frases ruins.
- **SDK `google-genai`**: confirmar a unidade do `timeout` e como desligar as retentativas internas; a API do SDK muda com frequência (verificar a documentação da versão instalada).
- **Preços desatualizados**: o custo é estimado com os preços das variáveis de ambiente; se o Google mudar preços, o gasto exibido diverge do faturado até o usuário atualizar. O runbook registra onde conferir.
- **Deploy depende do segredo**: sem `deploy/secrets/gemini_api_key` na VPS, o `compose up` falha. T-020 antes do merge.
- **Testes de concorrência** (`SKIP LOCKED`, colisão de lema) usam sessões com commit real e precisam limpar os dados, como `test_terms_concurrency.py`.
- **Polling**: 3 s com a lista aberta gera uma requisição leve a cada 3 s só enquanto há termos processando; aceitável para um usuário. Substituir por push é evolução futura.
- **Fuso horário na imagem**: `tzdata` como dependência Python garante `ZoneInfo("America/Sao_Paulo")` na imagem slim.
- **Custo em dev**: sem adapter falso, o `just dev` gasta centavos com a chave real; sem chave, os termos locais terminam `failed` (comportamento esperado).

## 10. Fora do Escopo Técnico

| Item | Motivo |
|---|---|
| Push em tempo real (WebSocket/SSE) | Polling resolve para um usuário; evolução futura registrada |
| Tabela de modelos e preços no banco | Um modelo só; variáveis de ambiente bastam |
| Comparação formal entre provedores/modelos | Decisão do usuário: começar pelo mais barato e acompanhar |
| Adapter de LLM falso para dev | Decisão do usuário: dev usa a chave real |
| Paralelismo no worker / vários workers | Volume baixo; sequencial simplifica RN-014 e a recuperação |
| Tabela genérica de jobs | O termo é o item da fila; nenhum outro tipo de job nesta entrega |
| Testes E2E com Playwright | Adiados desde a E1 |
| TTS, imagens, mnemônicas, cartões, FSRS, modelo do aprendiz | Entregas futuras |
| Edição de colocações, sinônimos, antônimos, confusões, formas, CEFR, frequência; adicionar/remover/reordenar sentidos | Fora do escopo do FRD |
| Regenerar só as frases; histórico de versões; custo por termo; alertas de custo | Fora do escopo do FRD |
| Escolha de provedor/modelo pela interface; IPA britânico; fusão manual livre | Fora do escopo do FRD |
