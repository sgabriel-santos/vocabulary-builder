# Blueprint Técnico — Áudio dos termos e das frases (E4)

> Entrega **E4** (F-11, áudio de referência por TTS). Documento autocontido; derivado do [FRD](frd-term-audio.md), resumido na seção 1.6 já com os ajustes decididos no blueprint. Decisões fechadas com o usuário em 2026-12-07.

## 1. Contexto

### 1.1 O que a funcionalidade resolve

O usuário aprende inglês principalmente com vídeos: ouve as palavras antes de vê-las escritas. Até a E3, o app mostra só o texto e a IPA. Na E4, o texto do termo e cada frase (de contexto das ocorrências, de exemplo da IA e próprias) ganham **áudio com voz natural americana**, gerado automaticamente pelo worker depois do enriquecimento, guardado e reaproveitado. O usuário ouve com um toque no detalhe do termo e no cartão de revisão (frente e verso), ouve as frases a 0,75× e pode ligar a reprodução automática na revisão.

Telas mobile-first com os componentes atuais, sem polimento visual (repaginação adiada).

### 1.2 Decisões tomadas no blueprint

| Decisão | Escolha | Motivo |
|---|---|---|
| Serviço de TTS | **Google Cloud Text-to-Speech**, voz **`en-US-Chirp3-HD-Achird`** (masculina), MP3, REST `v1/text:synthesize`, isolado atrás do port `TTSProvider` | Usuário ouviu amostras reais (Gemini 3.8 Flash/Flash-Lite TTS, Chirp 3 HD Kore/Charon e as 16 vozes masculinas, Neural2 F/J). Achou o Gemini mais natural, mas escolheu o Chirp 3 HD pelo custo: franquia de 1M de caracteres/mês, que cobre o uso previsto. Neural2 descartado por estar na seção "legados" |
| Alternativa registrada | Gemini 3.8 Flash-Lite TTS (Interactions API) | Voz mais natural na avaliação do usuário; sem franquia; vira outro adapter do mesmo port |
| Autenticação do TTS | Service account (JSON) | O Cloud TTS recusa chave de API ("API keys are not supported by this API") |
| Armazenamento | **Disco da VPS**: volume Docker `audio_data`; o worker grava, a API lê e serve em `GET /api/v1/audio/{id}` com a sessão; port `AudioStorage` com adapter de sistema de arquivos | ~30 MB no backlog, ~2 MB/mês. Sem infraestrutura nem segredo novo; acesso pela sessão (revogável) em vez de URL assinada; mesma origem. **MinIO descartado** (repositório arquivado em 2026-04-25, só código-fonte). **R2** fica como caminho de migração (outro adapter) quando houver arquivos grandes |
| Geração | **Automática** no worker (não sob demanda) | Com o volume do usuário, os dois custam zero; sob demanda perderia a resposta instantânea (RF-009) e poria o TTS no caminho da requisição. Sob demanda fica como evolução para muitos usuários |
| Trava mensal | O worker só gera enquanto os caracteres do mês < `TTS_FREE_CHARS_PER_MONTH` (900 mil, folga sobre 1M), se `TTS_STOP_AT_FREE_TIER=true` (padrão) | Garantia de custo zero; atingido o teto, os textos esperam o mês seguinte |
| Custo registrado (FRD §11.2) | **Custo real**: zero dentro da franquia mensal, preço de tabela (US$ 30/1M caracteres) acima | O limite diário protege dinheiro real; a preço de tabela, o backlog levaria ~8 dias sem gasto real |
| Reserva para o enriquecimento (FRD §11.1) | **Sem reserva** | Com o custo real, o áudio dentro da franquia não consome o limite; a prioridade (RN-005) continua valendo |
| Fila de áudio | Tabela `audio_clips` = áudio **e** item da fila (padrão do ADR 0014); o worker faz uma **reconciliação** idempotente (conjunto desejado × existente) em vez de gatilhos nos casos de uso | Cobre de uma vez geração inicial, texto novo ou alterado, backlog, limpeza, fusão, reprocessamento, troca de voz e perda do volume, sem tocar nos casos de uso das E1–E3 |
| Textos com áudio | Textos de **termos com enriquecimento vigente** (`ready`, reprocessando, ou `failed` depois de já ter sido `ready`); `unrecognized` não tem (o enriquecimento é apagado) | Áudios seguem disponíveis no reprocessamento (FRD §7); a revisão da E3 mostra cartões desses termos; evita apagar e regerar tudo a cada reprocessamento que falha |
| Identidade do áudio | Único por (`user_id`, `voice`, sha256 do texto sem espaços nas pontas) | RN-002; o hash evita o limite de tamanho do índice btree (contexto tem até 1.000 caracteres) |
| Duração do áudio | Não registrada | Nenhuma tela usa; exigiria ler o MP3 |
| Prioridade do enriquecimento | O laço tenta o enriquecimento antes de cada áudio | RN-005; uma captura espera no máximo um áudio (~1 s) |
| Erro de configuração do TTS | Texto continua `pending` sem gastar tentativa; a fila de áudio pausa 10 min | RN-006, sem martelar o serviço |
| Pré-carregamento (RF-009) | A sessão devolve também os áudios do **próximo cartão provável** (`upcoming_audio`) | Melhor tentativa, sem estado no servidor (ADR 0016) |
| Ajustes no FRD | RN-001, RF-002 (sai "frase da IA editada": a API não permite editar frases da IA), RN-004 (trava mensal), RN-007 (custo real), RN-009 (acesso pela sessão), §9 e §11 | Aplicados na T-017 |
| ADRs | `0017-tts-google-cloud-chirp3.md`, `0018-audio-storage-vps-volume.md`; nota no ADR 0014 sobre a reconciliação | Decisões arquiteturais novas |

### 1.3 Fatos verificados (2026-12-07)

**Cloud TTS** (páginas oficiais, catálogo de preços e chamadas reais):
- Preços (página de preços e Cloud Billing Catalog API, serviço `services/02DA-B362-D983`): **Chirp 3: HD**, SKU `F977-2280-6F1B`, 0–1.000.000 caracteres grátis, depois US$ 0,00003/caractere; `aggregationInfo = {aggregationLevel: ACCOUNT, aggregationInterval: MONTHLY}` → **franquia mensal por conta de faturamento**. Neural2 (legado): SKU `FEBD-04B6-769B`, 1M grátis/mês, US$ 16/1M.
- Contagem: todos os caracteres enviados, inclusive espaços.
- Limites: 5.000 bytes por requisição; 200 requisições/min por projeto para Chirp 3 HD.
- Autenticação: OAuth/service account; chave de API recusada (401 `CREDENTIALS_MISSING`). A service account **não precisa de papel IAM**; basta a API ativada no projeto (`gen-lang-client-0005564064`, o mesmo da chave do Gemini, faturamento Nível 1).
- Requisição usada nas amostras: `POST https://texttospeech.googleapis.com/v1/text:synthesize`, corpo `{"input": {"text": …}, "voice": {"languageCode": "en-US", "name": "en-US-Chirp3-HD-Achird"}, "audioConfig": {"audioEncoding": "MP3"}}`, header `Authorization: Bearer <token>`; resposta `{"audioContent": "<base64>"}`. Latência medida: 0,5–1,5 s. Tamanho: ~9 KB para uma frase de 50 caracteres; ~3–5 KB para um termo.
- Token: `google.oauth2.service_account.Credentials.from_service_account_file(path, scopes=["https://www.googleapis.com/auth/cloud-platform"])` + `refresh(google.auth.transport.requests.Request())` (síncrono; `google-auth` e `requests` já estão no ambiente como dependências transitivas do `google-genai`).
- Vozes `en-US` Chirp 3 HD: 30 (14 femininas, 16 masculinas), listadas por `GET /v1/voices?languageCode=en-US`.

**Alternativa (Gemini TTS)**: modelos `gemini-3.8-flash-lite-tts` e `gemini-3.8-flash-tts` ("New"); pela Interactions API (`client.interactions.create(model, input=[{type: user_input, content: [{type: text, text}]}], response_format={"type": "audio"}, generation_config={"speech_config": [{"voice": "Kore"}]})`), não pelo `generateContent` (recusa `speechConfig`). WAV 24 kHz mono 16 bits; ~24 tokens de áudio por segundo. Preços: Flash-Lite US$ 0,50/1M tokens de texto e US$ 6/1M de áudio até 31/12/2026, US$ 1 e US$ 12 a partir de 2027; Flash US$ 9 → US$ 18; **sem franquia** no plano pago. Não detecta sotaque por parâmetro (a voz define).

**Armazenamento**:
- MinIO: `github.com/minio/minio` arquivado em 2026-04-25 ("THIS REPOSITORY IS NO LONGER MAINTAINED"); edição comunitária só como código-fonte; último release `RELEASE.2025-10-15T17-29-55Z`.
- Cloudflare R2: 10 GB-mês, 1M operações Classe A e 10M Classe B grátis por mês; saída gratuita; URLs assinadas de 1 s a 7 dias, só no domínio `<account>.r2.cloudflarestorage.com`.
- Starlette 1.10 (`FileResponse`) trata `Range`/`If-Range` e envia `accept-ranges: bytes` (o Safari do iOS exige para `<audio>`).

**Ambiente local**: inspeção TLS (Cato); chamadas HTTPS fora do Python/uv podem precisar de `REQUESTS_CA_BUNDLE`/`SSL_CERT_FILE` apontando para `/etc/ssl/certs/ca-certificates.crt` + `~/cato-ca.cer`. Credencial local em `~/.config/vocab/gcp-tts.json` (`chmod 600`, fora do repositório).

### 1.4 Arquitetura relevante (estado após a E3)

- **Backend em camadas**: `domain/` puro (`domain/terms.py`: `TermStatus`, `TERM_MAX = 200`, `CONTEXT_MAX = 1000`; `domain/enrichment.py`: `SENTENCE_MAX = 300`, `SentenceOrigin`, `LLMOperation` (`enrich_term`, `enrich_term_repair`), `ProcessingOutcome`, `day_start_utc(now)` em `America/Sao_Paulo`, `DEFAULT_DAILY_COST_LIMIT`; `domain/review.py`: `plan_session` → `SessionPlan(next_card_id, summary)`); `application/` com casos de uso usando `AsyncSession` direto; `ports/` (`Clock`, `LLMProvider` com `LLMTransientError`/`LLMConfigError`, `PasswordHasher`, `Scheduler`); `adapters/` (`db/models/`, `llm/gemini.py`, `scheduling/`, `security/`, `clock.py`); `api/v1/` com erros estruturados em `api/v1/errors.py` (`_SIMPLE_ERRORS`, `DailyLimitReached` → 409 `daily_limit_reached` com `spent`/`limit`); composition root em `core/container.py`.
- **Modelos**: `terms` (`text`, `status`, fila: `queued_at`, `processing_id`, ...); `occurrences` (`context_sentence` até 1.000, `sense_index`); `term_enrichments` (1:1; apagado quando o termo fica `unrecognized`); `example_sentences` (`text` até 300, `origin` = `ai_generated|user_written`; frases da IA **não são editáveis**: `update_sentence` levanta `SentenceNotEditable`; o reprocessamento troca todas); `user_settings` (`daily_cost_limit_usd`, configurações de revisão, `updated_at`); `provider_call_logs` (`operation` com CHECK, `term_id` nulo com `SET NULL`, `processing_id` NOT NULL, `input_tokens`/`output_tokens`, `estimated_cost_usd`, `success`, `processing_outcome`); `cards`, `review_logs`.
- **Mutações que mudam textos com áudio** (não serão alteradas; a reconciliação as cobre): `application/enrichment/sentences.py` (`add_sentence`, `update_sentence` só próprias, `delete_sentence`), `application/terms/update_occurrence.py`, `delete_occurrence.py`, `capture.py`, `bulk_import.py`, `update_term.py` (texto editado → reprocessamento), `delete_term.py`, `application/enrichment/merge.py` (move ocorrências e frases próprias, exclui o absorvido), `application/enrichment/process.py` (`apply_result`: `_replace_ai_sentences`, `unrecognized` apaga o enriquecimento).
- **Processamento (E2)**: `workers/__main__.py` monta `run_worker(session_factory, llm, clock, ProcessingConfig, stop, poll_seconds, heartbeat_path)` em `workers/enrichment.py`: `reset_interrupted` na partida, `process_next` (`claim_next` com `SKIP LOCKED` filtrando o gasto do dia na própria consulta; `run_processing` com 3 tentativas transitórias e espera `retry_base_seconds * 2**(n-1)`; `_log_call` grava o custo numa transação própria), heartbeat em arquivo a cada 10 s. `application/enrichment/budget.py`: `budget_status`, `spent_today`, `limit_reached`, `avg_cost_per_term` (só `processing_outcome` em `ready|unrecognized`).
- **Leitura**: `application/terms/get_term.py` monta `TermDetail` (`occurrences: list[OccurrenceView]`, `sentences: list[SentenceView]`, `enrichment`, `review`); `application/review/session.py` monta `ReviewCardView` (`term: TermRefView(id, text, ipa)`, `front: FrontView(text, highlight, kind) | None`, `back.senses[].example: ExampleView(text, translation_pt) | None`).
- **Configurações**: `application/enrichment/settings.py` (`get_settings`, `update_settings`), `settings_view.py`, `api/v1/settings.py`, `schemas/settings.py`; a E3 acrescentou a seção de revisão no mesmo endpoint.
- **Frontend**: `features/terms/{TermDetail,OccurrenceItem}.tsx`, `features/enrichment/{SentenceList,EnrichmentView}.tsx`, `features/enrichment/polling.ts` (`POLL_INTERVAL_MS = 3000`), `features/review/{CardFront,CardBack,ReviewSession,useReviewSession,useReviewHotkeys}.tsx|ts`, `features/settings/SettingsForm.tsx`; `$api` em `src/api/client.ts`; MSW em `src/test/`.
- **Infra**: `compose.yaml` (dev: só Postgres); `deploy/compose.prod.yaml` (`db`, `migrate`, `api`, `worker`, `web`; segredos `postgres_password` e `gemini_api_key` em `deploy/secrets/`; worker com limite de 256 MB e `stop_grace_period: 90s`); `backend/Dockerfile` cria o usuário `app` (uid 1000) e roda como ele; `deploy/backup.sh` envia só o `pg_dump` (age → rclone → R2 `vocab-backups`); `justfile`: `just dev` roda API, worker e frontend.

### 1.5 Stack e convenções

| Item | Valor |
|---|---|
| Backend | Python 3.14, uv, FastAPI 0.165, Starlette 1.10, Pydantic v2, SQLAlchemy 2.0 async, psycopg 3, Alembic, structlog, httpx, google-auth |
| Frontend | Node 26, pnpm, React, TS strict, Vite, TanStack Router/Query, openapi-fetch + openapi-react-query, Tailwind v4, shadcn/ui |
| Banco | PostgreSQL 18 |
| Testes backend | `unit` (sem banco), `integration` (Postgres via testcontainers), `api` (app via `httpx.AsyncClient`; fixtures `client`, `auth_client`, `user`, `other_user`, `fake_clock`, `db_session`) |
| Testes frontend | Vitest + Testing Library + MSW (`openapi-msw`) |
| Comandos | `just lint`, `just typecheck`, `just test`, `just gen-client`, `just migrate`, `just dev`, `just dev-worker` |

Convenções: código, nomes, endpoints e commits em inglês; documentação e interface em pt-BR; JSON em `snake_case`; tabelas no plural; regras em `domain/`/`application/`, nunca nos routers; provedores externos só via port, com fake em `tests/fakes/`; lógica de tempo via `Clock`; comentários só para o *porquê*; arquivos gerados (`schema.d.ts`, `routeTree.gen.ts`) não são editados à mão; **nenhuma API paga em testes automatizados**; `just gen-client` após mudar rotas ou schemas; segredos só em `/run/secrets` em produção; `.env.example` atualizado. Commits em Conventional Commits, com aprovação do usuário antes de cada um.

### 1.6 Requisitos do FRD (resumo, com os ajustes do blueprint)

**Conceitos.** *Texto com áudio*: texto do termo, frases da IA, frases de contexto das ocorrências e frases próprias, **de termos com enriquecimento vigente**. *Áudio*: fala de um texto, voz neural natural americana. *Áudio do texto exato*: pertence ao texto que fala; mudar o texto exige áudio novo; textos iguais compartilham o áudio. *Fila de áudio*: textos com áudio ainda sem áudio, processados pelo worker. *Dia* e *limite diário de custo*: os da E2 (dia de Brasília).

**Requisitos funcionais.**

| ID | Resumo |
|---|---|
| RF-001 | Quando um termo ganha enriquecimento (primeiro `ready` ou reprocessamento), seus textos com áudio sem áudio entram na fila |
| RF-002 | Texto com áudio novo ou alterado entra na fila se não houver áudio para o texto exato: frase própria adicionada/editada; ocorrência nova com frase ou frase de contexto editada; texto do termo editado (depois do reprocessamento); textos que chegam por fusão. Edições que não mudam o texto não geram áudio. *(Ajuste: "frase da IA editada" removida; a API não permite.)* |
| RF-003 | Backlog: na entrada da E4, todos os textos com áudio dos termos existentes entram na fila, processados aos poucos (RN-004, trava mensal) e depois do enriquecimento (RN-005) |
| RF-004 | No detalhe, áudio que falhou de vez oferece "Gerar áudio de novo": volta à fila com tentativas zeradas; recusado com mensagem se o limite diário foi atingido |
| RF-005 | Botão de ouvir sempre visível em cada texto com áudio das telas da RF-006 e RF-007: **disponível** (toca; tocar de novo recomeça), **gerando** (desativado, "Áudio sendo gerado"), **falhou** (desativado, "Não foi possível gerar o áudio"). Um áudio por vez: começar outro interrompe o atual |
| RF-006 | Detalhe do termo: botão ao lado do termo e de cada frase (contexto, IA, próprias). Termos sem enriquecimento não mostram botões |
| RF-007 | Cartão de revisão, frente e verso: botão do termo em destaque; botão discreto em cada frase exibida (frase da frente; frases da IA dos outros sentidos no verso). Não revelam o verso nem interferem nas notas |
| RF-008 | Cada frase com botão tem também o botão de tartaruga: mesmo áudio a 0,75×, sem mudar o tom; mesmos estados. O termo não tem |
| RF-009 | Áudios do cartão atual e do próximo (termo e frase da frente) chegam ao aparelho antes de serem pedidos |
| RF-010 | Configurações ganham a seção "Áudio": "Tocar o termo automaticamente" e "Tocar a frase automaticamente", desligadas por padrão. Ligadas, tocam quando a **frente** aparece na revisão; com as duas, termo e depois frase. Não tocam no detalhe, nem sem áudio disponível; bloqueio do navegador é ignorado em silêncio |
| RF-011 | Áudio que deixou de corresponder a qualquer texto com áudio do usuário é apagado (frase editada/excluída, frases da IA substituídas, ocorrência excluída, termo excluído ou absorvido) |

**Regras de negócio.**

| ID | Resumo |
|---|---|
| RN-001 | Têm áudio, em termos com enriquecimento vigente: texto do termo, frases da IA, frases de contexto, frases próprias. Não têm: definições, traduções, colocações, notas, etc. *(Ajuste: "termos com enriquecimento vigente" no lugar de "termos `ready`".)* |
| RN-002 | Áudio identificado por texto exato + voz + usuário; textos iguais do mesmo usuário compartilham um áudio; só o espaço nas pontas é desconsiderado |
| RN-003 | Uma única voz neural natural, sotaque americano; o usuário não escolhe |
| RN-004 | Mesmo limite diário do enriquecimento: o gasto do dia soma os dois; atingido, nenhuma geração nova começa e os textos ficam "gerando"; recomeça na virada do dia; limite zero pausa o áudio. *(Acréscimo: trava mensal — com `TTS_STOP_AT_FREE_TIER`, nenhuma geração começa quando os caracteres do mês atingem `TTS_FREE_CHARS_PER_MONTH`; recomeça no mês seguinte.)* |
| RN-005 | Enquanto houver termos `pending` processáveis, eles vêm antes de qualquer áudio; entre áudios, ordem de entrada na fila |
| RN-006 | Falhas transitórias (indisponibilidade, tempo esgotado, limite de requisições): até 3 tentativas com espera crescente; depois "falhou", que só volta por RF-004 ou por mudança do texto. Falhas de configuração (credencial, voz): texto fica na fila, sem gastar tentativas, registradas como erro |
| RN-007 | Cada chamada ao TTS é registrada como as chamadas de IA (`provider_call_logs`), com caracteres e custo. *(Ajuste: custo **real** — zero enquanto o mês estiver dentro da franquia configurada, preço de tabela acima.)* Chamada sem resposta: custo zero |
| RN-008 | Áudio gerado é guardado e reaproveitado em toda reprodução; só é regerado quando o texto muda ou por pedido manual após falha |
| RN-009 | Áudios, configurações e registros pertencem ao usuário. Um usuário nunca obtém o áudio de outro. *(Ajuste: o acesso ao arquivo exige a sessão autenticada do dono, em vez de endereço assinado que expira.)* |

**Edge cases do FRD**: TTS fora do ar → retentativas e "falhou"; limite atingido → espera o dia seguinte ("gerando"); "Gerar áudio de novo" com limite atingido → recusa com a mensagem da E2 ("Limite diário de custo atingido. Tente amanhã ou aumente o limite nas configurações."); captura durante o backlog → enriquecimento passa à frente; áudio consumiu o saldo antes de uma captura → captura espera o dia seguinte; frase editada enquanto o áudio antigo toca → a reprodução termina e o botão passa a "gerando"; mesma frase em dois lugares → um áudio; arquivo não carrega (rede) → botão volta ao normal e mostra "Não foi possível tocar o áudio.", novo toque tenta de novo; navegador bloqueia autoplay → nada toca; reprocessamento → áudios atuais disponíveis, frases da IA substituídas perdem o áudio e as novas entram na fila; termo `failed` (nunca `ready`) ou `unrecognized` → sem botões; texto longo (contexto no limite) → gerado normalmente, custo proporcional.

**Critérios de aceite** (validados em produção na T-018): (1) termo e frases ganham áudio sem ação do usuário, inclusive o backlog; (2) voz natural americana aprovada nas amostras (**cumprido no blueprint**: Achird); (3) detalhe com botões no termo e nas frases, e tartaruga nas frases; (4) cartão com botões na frente e no verso, sem atraso perceptível no celular, inclusive no cartão seguinte; (5) autoplay desligado por padrão; ligado, toca ao aparecer a frente; (6) editar uma frase gera o áudio novo, o botão mostra "Áudio sendo gerado" e o áudio antigo some; (7) botões desativados com o motivo; após 3 falhas, "Gerar áudio de novo" funciona; (8) custo do áudio no gasto do dia; com o limite atingido, os áudios esperam e uma captura nova é enriquecida antes; (9) áudio de outro usuário inacessível; acesso exige a sessão.

## 2. Modelos de Dados (migração `0005_audio`)

### 2.1 `audio_clips` (novo)

O áudio e, ao mesmo tempo, o item da fila de áudio (ADR 0014).

| Coluna | Tipo | Nulo | Padrão | Regra | Origem |
|---|---|---|---|---|---|
| `id` | UUID (v7) | não | — | PK; compõe o nome do arquivo | — |
| `user_id` | UUID FK `users.id` `ON DELETE CASCADE` | não | — | Isolamento | RN-009 |
| `voice` | `String(64)` | não | — | Valor de `TTS_VOICE` no momento da criação | RN-002, RN-003 |
| `text` | `Text` | não | — | Texto exato, sem espaço nas pontas | RN-002 |
| `text_hash` | `LargeBinary` (`bytea`, 32 bytes) | não | — | `sha256(text.encode("utf-8"))` | RN-002 |
| `status` | `String(16)` | não | `'pending'` | CHECK em `pending|generating|ready|failed` | §5 |
| `attempts` | `SmallInteger` | não | `0` | CHECK `attempts BETWEEN 0 AND 3` | RN-006 |
| `processing_id` | UUID | sim | — | Reserva | ADR 0014 |
| `queued_at` | `timestamptz` | não | — | Posição na fila | RN-005 |
| `ready_at` | `timestamptz` | sim | — | Conclusão | FRD §5.2 |
| `size_bytes` | `Integer` | sim | — | Tamanho do arquivo | FRD §5.2 |
| `mime_type` | `String(32)` | sim | — | `audio/mpeg` | FRD §5.2 |
| `last_error_code` | `String(64)` | sim | — | Último erro | RN-006 |
| `created_at`, `updated_at` | `timestamptz` | não | `now()` | `TimestampMixin` | — |

Restrições e índices:
- `UniqueConstraint("user_id", "voice", "text_hash")` → `uq_audio_clips_user_id_voice_text_hash`.
- `Index("ix_audio_clips_queue", "queued_at", "id", postgresql_where=status = 'pending')`.
- `CheckConstraint(in_list("status", AudioStatus))`, `CheckConstraint("attempts BETWEEN 0 AND 3")`.

**Arquivo**: chave `"{user_id}/{id}.mp3"`, relativa a `AUDIO_STORAGE_DIR`. Não é guardada; `domain/audio.py: storage_key(user_id, clip_id)`.

### 2.2 `user_settings` (colunas novas)

| Coluna | Tipo | Padrão | Origem |
|---|---|---|---|
| `autoplay_term` | `Boolean NOT NULL` | `false` | RF-010 |
| `autoplay_sentence` | `Boolean NOT NULL` | `false` | RF-010 |

### 2.3 `provider_call_logs` (alterações)

- Coluna nova `input_characters Integer NULL` (RN-007).
- O enum `LLMOperation` (em `domain/enrichment.py`) é renomeado para `ProviderOperation`, com o valor novo `SYNTHESIZE_SPEECH = "synthesize_speech"`; o CHECK `operation` é recriado (`ck_provider_call_logs_operation`).
- Registro de uma chamada de áudio: `provider = "google_cloud_tts"`, `model = <voz>`, `operation = "synthesize_speech"`, `term_id = NULL` (o áudio pode servir a vários termos), `processing_id = audio_clips.processing_id`, `input_tokens = output_tokens = NULL`, `input_characters = len(text)` no sucesso e `NULL` na falha, `estimated_cost_usd` = §6.4 (zero na falha), `processing_outcome = NULL` (fica fora do `avg_cost_per_term`).

### 2.4 Migração `0005_audio.py` (revisada à mão; `revision="0005"`, `down_revision="0004"`)

1. `create_table("audio_clips", ...)` com as restrições e o índice parcial da §2.1.
2. `add_column("user_settings", autoplay_term/autoplay_sentence, server_default=false())`.
3. `add_column("provider_call_logs", input_characters)`; `drop_constraint`/`create_check_constraint` do `operation` com os três valores.
4. Sem backfill: a reconciliação do worker cria as linhas do backlog (RF-003).
5. `downgrade` desfaz na ordem inversa (o CHECK volta aos dois valores; linhas `synthesize_speech` são apagadas antes).

Compatível com a versão anterior: a API e o worker antigos ignoram a tabela e as colunas novas.

### 2.5 Configuração nova (`core/config.py`, `.env.example`)

| Variável | Tipo | Padrão | Uso |
|---|---|---|---|
| `TTS_VOICE` | str | `en-US-Chirp3-HD-Achird` | Voz (mudar regera todos os áudios via reconciliação) |
| `TTS_LANGUAGE_CODE` | str | `en-US` | Idioma da requisição |
| `TTS_USD_PER_MCHAR` | Decimal | `30` | Preço de tabela por 1M de caracteres |
| `TTS_FREE_CHARS_PER_MONTH` | int | `900000` | Franquia considerada (folga sobre 1M) |
| `TTS_STOP_AT_FREE_TIER` | bool | `true` | Trava mensal |
| `TTS_TIMEOUT_SECONDS` | float | `30` | Tempo limite da chamada |
| `TTS_RETRY_BASE_SECONDS` | float | `2` | Espera base entre tentativas |
| `TTS_CONFIG_ERROR_PAUSE_SECONDS` | float | `600` | Pausa da fila de áudio após erro de configuração |
| `GCP_TTS_CREDENTIALS_FILE` | Path \| None | `None` | JSON da service account. Dev: `~/.config/vocab/gcp-tts.json`; prod: `/run/secrets/gcp_tts_credentials` |
| `AUDIO_STORAGE_DIR` | Path | `.data/audio` (relativo a `backend/`) | Prod: `/data/audio` |

Sem `GCP_TTS_CREDENTIALS_FILE`, o adapter levanta `TTSConfigError("credentials_missing")` (a fila de áudio pausa; o enriquecimento segue). `.data/` entra no `.gitignore`.

### 2.6 Mensagens da interface (pt-BR)

| Situação | Texto |
|---|---|
| Botão gerando | "Áudio sendo gerado" |
| Botão falhou | "Não foi possível gerar o áudio" |
| Ação de retry | "Gerar áudio de novo" |
| Falha ao tocar (rede, 404) | "Não foi possível tocar o áudio." |
| Retry com limite atingido | "Limite diário de custo atingido. Tente amanhã ou aumente o limite nas configurações." (mensagem existente da E2 para `daily_limit_reached`) |
| Rótulos acessíveis | "Ouvir" / "Ouvir devagar" (com o texto: "Ouvir: give up") |
| Configurações | Seção "Áudio": "Tocar o termo automaticamente", "Tocar a frase automaticamente", com a ajuda "Toca quando a frente do cartão aparece na revisão." |

## 3. Componentes e Módulos

### 3.1 Backend — novos

| Módulo | Responsabilidade | RF/RN |
|---|---|---|
| `app/domain/audio.py` | `AudioStatus` (`pending`, `generating`, `ready`, `failed`); `AudioUiStatus` (`ready`, `generating`, `failed`); `MAX_AUDIO_ATTEMPTS = 3`; `normalize_audio_text(text) -> str | None` (`strip`; vazio → `None`); `text_hash(text) -> bytes`; `storage_key(user_id, clip_id) -> str`; `ui_status(status | None) -> AudioUiStatus`; `month_start_utc(now)` (primeiro dia do mês de Brasília, em UTC); `tts_cost(chars, month_chars_before, free_chars, usd_per_mchar) -> Decimal`; `AudioConfig` (voz, preços, franquia, trava, esperas) | RN-002, RN-004, RN-006, RN-007 |
| `app/ports/tts.py` | `TTSResult(audio: bytes, mime_type: str, characters: int, latency_ms: int)`; `TTSError(code, message, latency_ms)`, `TTSTransientError`, `TTSConfigError`; `TTSProvider` (`provider`, `voice`, `async synthesize(text) -> TTSResult`) | RN-003, RN-006 |
| `app/ports/audio_storage.py` | `AudioStorage` (`async save(key, data)`, `async delete(key)`, `file_path(key) -> Path | None`) | RN-008, RF-011 |
| `app/adapters/tts/google_cloud.py` | `GoogleCloudTTS(credentials_file, voice, language_code, timeout)`: token da service account (refresh em `asyncio.to_thread`, renovado quando expira), `httpx.AsyncClient` para `v1/text:synthesize` com `audioEncoding: MP3`; erros: 429, 500, 502, 503, 504, `httpx.TimeoutException`, `httpx.TransportError` → transitório; 400 (voz/idioma inválidos), 401, 403, credencial ausente ou ilegível → configuração | RN-003, RN-006 |
| `app/adapters/storage/filesystem.py` | `FilesystemAudioStorage(base_dir)`: `save` grava `key + ".tmp"` e faz `os.replace` (atômico), criando o diretório do usuário; `delete` ignora arquivo inexistente; `file_path` devolve o caminho se o arquivo existir; I/O em `asyncio.to_thread` | RN-008 |
| `app/application/audio/reconcile.py` | `reconcile_audio(db, voice, now) -> list[str]` (§6.1): insere os textos desejados sem áudio, remove os sem uso e devolve as chaves de arquivo a apagar | RF-001 a RF-003, RF-011 |
| `app/application/audio/usage.py` | `month_characters(db, now) -> int` (soma global de `input_characters` das chamadas `synthesize_speech` com sucesso desde `month_start_utc`); `free_tier_reached(db, now, config) -> bool` | RN-004, RN-007 |
| `app/application/audio/process.py` | `ClaimedAudio(clip_id, user_id, processing_id, text)`; `claim_next_audio(db, now, config)`; `run_synthesis(db, claimed, tts, storage, clock, config) -> SynthesisOutcome`; `reset_interrupted_audio(db)`; `_log_call` (transação própria) | RN-004 a RN-007 |
| `app/application/audio/lookup.py` | `AudioRef(status: AudioUiStatus, clip_id: UUID | None)`; `audio_refs(db, user_id, voice, texts) -> dict[str, AudioRef]` numa consulta (`text_hash IN …`) | RF-005 |
| `app/application/audio/retry.py` | `retry_audio(db, user_id, clip_id, now) -> AudioRef` | RF-004 |
| `app/application/audio/serve.py` | `audio_file(db, storage, user_id, clip_id) -> Path`; sem arquivo → `ready → pending` e `AudioNotFound` | RN-008, RN-009 |
| `app/application/audio/errors.py` | `AudioNotFound`, `AudioNotFailed` | — |
| `app/api/v1/audio.py` | `GET /audio/{clip_id}`, `POST /audio/{clip_id}/retry` | RF-004, RF-005, RN-009 |
| `app/api/v1/schemas/audio.py` | `AudioRefOut` (`status`, `clip_id`) | RF-005 |
| `app/adapters/db/models/audio_clip.py` | Modelo ORM `AudioClip` | — |
| `app/workers/loop.py` | Laço único (enriquecimento → reconciliação → áudio), heartbeat (substitui o laço de `workers/enrichment.py`, que mantém `process_next` e `reset_interrupted`) | RN-005 |
| `migrations/versions/0005_audio.py` | §2.4 | — |
| `tests/fakes/tts.py` | `FakeTTSProvider`: fila programável de respostas (`TTSResult` ou erro), registro dos textos pedidos | — |
| `tests/fakes/audio_storage.py` | `InMemoryAudioStorage` (dict) para testes de aplicação; `file_path` grava em `tmp_path` quando o teste precisa de arquivo | — |

### 3.2 Backend — alterados

| Módulo | Mudança | RF/RN |
|---|---|---|
| `app/domain/enrichment.py` | `LLMOperation` → `ProviderOperation` + `SYNTHESIZE_SPEECH` (atualizar os usos em `process.py` e no modelo) | RN-007 |
| `app/adapters/db/models/{provider_call_log,user_settings,__init__}.py` | Colunas novas; exporta `AudioClip` | — |
| `app/core/config.py` | Variáveis da §2.5 (`_empty_as_none` também para `gcp_tts_credentials_file`) | — |
| `app/core/container.py` | `get_audio_config()`, `get_audio_storage()`, `get_tts_provider(settings)` | — |
| `app/workers/__main__.py` | Monta TTS, storage e `AudioConfig`; aviso `gcp_tts_credentials_missing` se ausente; chama `workers/loop.run_worker` | — |
| `app/application/terms/dto.py`, `get_term.py` | `TermDetail.audio: AudioRef | None`; `OccurrenceView.context_audio: AudioRef | None`; `SentenceView.audio: AudioRef | None`. `None` quando o termo não tem enriquecimento ou não há texto | RF-006 |
| `app/application/enrichment/sentences.py` | `_view` com `audio=None` (respostas de criação/edição; o detalhe é recarregado em seguida) | — |
| `app/application/review/dto.py`, `session.py` | `TermRefView.audio`, `FrontView.audio`, `ExampleView.audio`; `ReviewSessionView.upcoming_audio: tuple[AudioRef, ...]` | RF-007, RF-009 |
| `app/domain/review.py` | `SessionPlan.upcoming_card_id` (§6.6) | RF-009 |
| `app/application/enrichment/settings.py`, `settings_view.py`, `api/v1/settings.py`, `schemas/settings.py` | `autoplay_term`, `autoplay_sentence` (GET e PUT; PUT sem os campos mantém os valores, como as outras seções) | RF-010 |
| `app/api/v1/schemas/{terms,review}.py`, `router.py`, `errors.py` | `AudioRefOut` nos schemas; rotas de áudio; `AudioNotFound` → 404 `audio_not_found`, `AudioNotFailed` → 409 `audio_not_failed` | — |
| `backend/Dockerfile` | `RUN mkdir -p /data/audio && chown app:app /data/audio` antes do `USER app` (o volume nomeado herda o dono) | — |
| `backend/pyproject.toml` | `google-auth` como dependência direta (já presente como transitiva; `uv lock`) | — |

### 3.3 Frontend

| Onde | O quê | RF/RN |
|---|---|---|
| `src/features/audio/audio-player.ts` | Singleton com um `HTMLAudioElement`: `play(url, {rate})` interrompe o atual, recomeça do início, define `playbackRate` (1 ou 0,75) com `preservesPitch = true`; `onEnded`; erro → callback; `stop()`; `subscribe` para o botão saber o que está tocando | RF-005, RF-008 |
| `src/features/audio/audio-url.ts` | `audioUrl(clipId) = /api/v1/audio/${clipId}` | — |
| `src/features/audio/AudioButton.tsx` | Props `audio: AudioRef | null`, `label`, `variant: "term" | "sentence"`, `slow?: boolean`. Disponível → toca; gerando/falhou → `disabled` com `title`/`aria-label` do motivo (§2.6). Ícone de alto-falante (tartaruga no `slow`). `onClick` com `stopPropagation` e `type="button"`. Erro ao tocar → toast "Não foi possível tocar o áudio." | RF-005, RF-008 |
| `src/features/audio/SentenceAudio.tsx` | Par de botões (normal + tartaruga) para frases | RF-008 |
| `src/features/audio/prefetch.ts` | `prefetchAudio(refs)`: `fetch(url, {credentials: "same-origin"})` dos `ready` ainda não aquecidos (Set em memória), ignorando erros | RF-009 |
| `src/features/audio/useAutoplay.ts` | Recebe o cartão (id + lado) e as configurações; quando a frente aparece, toca o termo (se ligado e `ready`), e no `ended` a frase (se ligada e `ready`); `play()` rejeitado (bloqueio) é ignorado; trocar de cartão para tudo (*nota da sessão 9: com autoplay ligado, o primeiro toque ou tecla chama `audioPlayer.unlock()`, que toca um silêncio para liberar o elemento no Safari do iOS*) | RF-010 |
| `src/features/terms/TermDetail.tsx` | Botão do termo ao lado do título (com enriquecimento); "Gerar áudio de novo" junto do botão que falhou; refetch a cada `POLL_INTERVAL_MS` enquanto algum `AudioRef` estiver `generating` (*nota da sessão 9: até `AUDIO_POLL_MAX_MS` = 2 min sem mudança nos áudios "gerando", para não consultar sem fim com a fila parada pelo limite ou pela trava; uma edição reinicia a contagem*) | RF-004, RF-006 |
| `src/features/terms/OccurrenceItem.tsx` | `SentenceAudio` ao lado da frase de contexto | RF-006 |
| `src/features/enrichment/SentenceList.tsx` | `SentenceAudio` em cada frase (IA e próprias) | RF-006 |
| `src/features/audio/RetryAudioButton.tsx` + `useRetryAudio.ts` | `POST /audio/{id}/retry`; erro `daily_limit_reached` → mensagem da §2.6; sucesso → invalida o detalhe | RF-004 |
| `src/features/review/CardFront.tsx`, `CardBack.tsx` | Botão do termo (destaque) e da frase da frente nos dois lados; `SentenceAudio` nas frases da IA do verso; teclas 1–4 e espaço continuam funcionando (os botões não pegam o foco do atalho) | RF-007 |
| `src/features/review/ReviewSession.tsx` | `prefetchAudio` do cartão atual (todos os textos) e de `upcoming_audio` a cada resposta; `useAutoplay`; `audioPlayer.stop()` ao trocar de cartão | RF-009, RF-010 |
| `src/features/settings/SettingsForm.tsx` | Seção "Áudio" com dois interruptores | RF-010 |
| `src/test/handlers.ts`, `test-data.ts` | `AudioRef` nos dados de teste; handler do retry | — |

### 3.4 Infra, configuração e documentação

| Arquivo | Mudança |
|---|---|
| `deploy/compose.prod.yaml` | Volume `audio_data`; `worker`: `audio_data:/data/audio` e segredo `gcp_tts_credentials`; `api`: `audio_data:/data/audio:ro`; `AUDIO_STORAGE_DIR=/data/audio` e `GCP_TTS_CREDENTIALS_FILE=/run/secrets/gcp_tts_credentials` via `.env` da VPS |
| `.env.example` | Variáveis da §2.5 |
| `.gitignore` | `.data/` |
| `deploy/README.md` | Runbook: criar `deploy/secrets/gcp_tts_credentials` (JSON da service account, `chmod 600`), variáveis no `.env`, acompanhar o backlog (consulta de `audio_clips` por status), o volume `audio_data` fica fora do backup de propósito (regerável) e como regerar (`docker volume rm` + reconciliação) |
| `docs/adr/0017-tts-google-cloud-chirp3.md`, `0018-audio-storage-vps-volume.md`, `0014` (nota), `README.md` | §7, T-017 |
| `docs/term-audio/frd-term-audio.md` | Ajustes da §1.6 |
| `docs/project-overview.md`, `docs/delivery-plan.md`, `AGENTS.md` | F-11, §8 (armazenamento), q3 (parte de arquivos resolvida), tabela de decisões |

## 4. Interfaces

### 4.1 `AudioRef` (schema `AudioRefOut`)

```json
{ "status": "ready" | "generating" | "failed", "clip_id": "uuid" | null }
```

Mapeamento (`domain/audio.ui_status`): sem linha → `generating` com `clip_id = null`; `pending`/`generating` → `generating` com o id; `failed` → `failed` com o id; `ready` → `ready` com o id. O frontend monta `/api/v1/audio/{clip_id}`.

### 4.2 `GET /api/v1/audio/{clip_id}`

- **Entrada**: cookie de sessão; o navegador pode enviar `Range`.
- **Saída**: `FileResponse(path, media_type="audio/mpeg")` com `Cache-Control: private, max-age=31536000, immutable` (o áudio de um id nunca muda). Suporte a `Range` pelo Starlette.
- **Comportamento**: `audio_file(...)` busca o clip por `id` **e** `user_id`; exige `status = ready`; pede `storage.file_path(key)`; se o arquivo não existir, faz `UPDATE … SET status='pending', queued_at=now, attempts=0, processing_id=NULL WHERE id=… AND status='ready'`, commit e `AudioNotFound`.
- **Erros**: 401 sem sessão (dependência atual); 404 `audio_not_found` (de outro usuário, inexistente, não pronto, arquivo ausente).
- **Schema OpenAPI**: `responses={200: {"content": {"audio/mpeg": {}}}}`; o frontend não usa o client gerado para esta rota (usa a URL direto no `<audio>`).

### 4.3 `POST /api/v1/audio/{clip_id}/retry`

- **Entrada**: —
- **Saída**: 200 `AudioRefOut` com `status = generating`.
- **Comportamento**: clip do usuário (`FOR UPDATE`); se não for `failed` → `AudioNotFailed`; se `limit_reached(db, user_id, now)` → `DailyLimitReached(spent, limit)`; senão `status='pending', attempts=0, queued_at=now, last_error_code=NULL`.
- **Erros**: 404 `audio_not_found`; 409 `audio_not_failed`; 409 `daily_limit_reached` (com `spent` e `limit`).

### 4.4 `GET /api/v1/terms/{term_id}` (alterado)

- `audio: AudioRefOut | null` (texto do termo); `occurrences[].context_audio: AudioRefOut | null`; `sentences[].audio: AudioRefOut | null`.
- `null` em tudo quando o termo não tem enriquecimento (`pending` na primeira vez, `failed` sem nunca ter ficado `ready`, `unrecognized`); `context_audio = null` para ocorrência sem frase.
- Respostas de `POST/PATCH` de frases e ocorrências mantêm o formato com `audio`/`context_audio = null` (o frontend recarrega o detalhe).

### 4.5 Revisão (alterados: `GET /review/session`, `POST /cards/{id}/reviews`, `POST /reviews/{id}/undo`)

- `card.term.audio: AudioRefOut`; `card.front.audio: AudioRefOut` (quando há frente); `card.back.senses[].example.audio: AudioRefOut` (quando há exemplo).
- `upcoming_audio: AudioRefOut[]`: áudios `ready` do termo e da frase da frente do próximo cartão provável (§6.6); lista vazia se não houver.
- Os cartões só existem para termos com enriquecimento, então os campos de áudio do cartão nunca são `null` (podem ser `generating`).

### 4.6 `GET`/`PUT /api/v1/settings` (alterado)

- Resposta: + `autoplay_term: bool`, `autoplay_sentence: bool`.
- PUT: campos opcionais; ausentes mantêm o valor atual; tipo inválido → 422 (validação padrão do FastAPI).

### 4.7 Worker

- Logs: `audio_reconciled` (inseridos, removidos), `audio_generated` (clip, caracteres, custo, latência), `audio_failed` (clip, código), `audio_config_error` (código; pausa), `audio_free_tier_reached` (uma vez por mês), `audio_file_delete_failed`.
- Nenhum texto do usuário nos logs (só ids e tamanhos).

### 4.8 Códigos de erro novos (`api/v1/errors.py`)

| Exceção | HTTP | Código |
|---|---|---|
| `AudioNotFound` | 404 | `audio_not_found` |
| `AudioNotFailed` | 409 | `audio_not_failed` |

## 5. Gestão de Estado

### 5.1 Estado do áudio (`audio_clips.status`)

| De | Evento | Para | Onde | Regra |
|---|---|---|---|---|
| (sem linha) | Reconciliação encontra texto desejado sem áudio para a voz atual | `pending`, `queued_at = now`, `attempts = 0` | `reconcile_audio` | RF-001 a RF-003 |
| `pending` | Reserva: fila de enriquecimento sem termo processável, gasto do dia < limite do usuário, trava mensal livre, sem pausa por erro de configuração | `generating`, `processing_id` novo | `claim_next_audio` | RN-004, RN-005 |
| `generating` | Sucesso: arquivo gravado; `UPDATE … WHERE processing_id = :p` encontra a linha | `ready`, `ready_at`, `size_bytes`, `mime_type`, `processing_id = NULL` | `run_synthesis` | RN-008 |
| `generating` | Sucesso, mas a linha sumiu ou o `processing_id` mudou | — (arquivo recém-gravado é apagado) | `run_synthesis` | RF-011 |
| `generating` | Falha transitória, `attempts < 3` depois do incremento | `generating` (espera `base × 2^(n−1)`) | `run_synthesis` | RN-006 |
| `generating` | 3ª falha transitória | `failed`, `last_error_code` | `run_synthesis` | RN-006 |
| `generating` | Erro de configuração | `pending` (`attempts` inalterado), pausa da fila de áudio | `run_synthesis` | RN-006 |
| `generating` | Worker reiniciado | `pending` | `reset_interrupted_audio` | — |
| `failed` | "Gerar áudio de novo" com limite não atingido | `pending`, `attempts = 0`, `queued_at = now` | `retry_audio` | RF-004 |
| `ready` | Arquivo ausente ao servir | `pending`, `queued_at = now` | `audio_file` | RN-008 |
| qualquer | Texto deixou de ser desejado, ou voz diferente de `TTS_VOICE` | linha removida; arquivo apagado após o commit | `reconcile_audio` | RF-011 |

Para o usuário, `pending` e `generating` (e a ausência de linha) são um único estado: "Áudio sendo gerado".

### 5.2 Guardas

- Reserva só com `status = 'pending'` (`SKIP LOCKED`).
- `retry` só a partir de `failed`; autocorreção só a partir de `ready` (`UPDATE … WHERE status = …`).
- Resultado da geração só é gravado se `processing_id` ainda bater.

### 5.3 Concorrência

- **Um único escritor de arquivos** (worker, sequencial). A API só lê arquivos e faz as duas transições condicionais acima.
- **Reconciliação × geração**: rodam no mesmo laço, nunca ao mesmo tempo. Um clip removido pela reconciliação enquanto outro worker gerasse (cenário futuro com mais workers) é tratado pela guarda do `processing_id`.
- **Arquivo apagado depois do commit**: se o processo cair entre o commit e a remoção, sobra um arquivo órfão (inofensivo; log `audio_file_delete_failed` quando a remoção falha).
- **Edição concorrente**: a reconciliação lê só dados commitados; uma frase editada entre duas reconciliações é vista na seguinte (no máximo `WORKER_POLL_SECONDS` depois, com a fila de enriquecimento vazia).
- **Retry × reconciliação**: o retry altera só `status/attempts/queued_at`; se a reconciliação remover o clip antes, o retry recebe 404 (texto já não existe).

## 6. Lógica de Negócio

### 6.1 Reconciliação (`application/audio/reconcile.py`; RF-001 a RF-003, RF-011, RN-001, RN-002)

```sql
-- desejados(user_id, text): termos com enriquecimento vigente
WITH t AS (
  SELECT terms.id, terms.user_id, terms.text
  FROM terms JOIN term_enrichments e ON e.term_id = terms.id
),
desired AS (
  SELECT user_id, btrim(text) AS text FROM t
  UNION SELECT t.user_id, btrim(s.text) FROM example_sentences s JOIN t ON t.id = s.term_id
  UNION SELECT t.user_id, btrim(o.context_sentence) FROM occurrences o JOIN t ON t.id = o.term_id
        WHERE o.context_sentence IS NOT NULL
)
SELECT user_id, text FROM desired WHERE text <> ''
```

```
reconcile_audio(db, voice, now):
    desired = executa a consulta acima               # poucos milhares de linhas
    rows = {(u, sha256(t)): t for u, t in desired}
    INSERT INTO audio_clips (id, user_id, voice, text, text_hash, status, attempts, queued_at)
        VALUES (uuid7(), u, voice, t, h, 'pending', 0, now) for cada (u, h) em rows
        ON CONFLICT (user_id, voice, text_hash) DO NOTHING
    removed = DELETE FROM audio_clips c
        WHERE c.voice <> :voice
           OR NOT EXISTS (desired d WHERE d.user_id = c.user_id AND sha256(d.text) = c.text_hash)
        RETURNING c.user_id, c.id, c.status
    commit
    return [storage_key(u, id) for u, id, status in removed if status == 'ready']
```

- O `btrim` do Postgres remove só espaços; os textos já chegam sem espaços nas pontas (validação das E1/E2). Para garantir a igualdade com o `strip()` do Python, a inserção usa `normalize_audio_text` sobre o texto devolvido pela consulta, e o hash é calculado em Python. O `NOT EXISTS` do `DELETE` compara pelo hash calculado em SQL com `sha256(convert_to(text, 'UTF8'))` (Postgres ≥ 11) sobre `btrim`. Teste de integração garante que os dois hashes coincidem.
- **Ajuste na implementação (T-005, 2026-12-07):** a identidade é calculada **só em Python**. A consulta devolve os textos crus; `normalize_audio_text` e `text_hash` montam o conjunto desejado; os clips existentes (`id`, `user_id`, `voice`, `text_hash`) são comparados em Python, e o `DELETE` remove por `id` (`RETURNING user_id, id, status`). Motivo: o `btrim` só remove espaço, enquanto o `strip()` remove também tab, quebra de linha e NBSP; um texto assim seria apagado e recriado a cada ciclo, regerando o áudio. O teste com acentos, aspas curvas e espaços variados nas pontas confirma a estabilidade e que o hash gravado é igual ao `sha256(convert_to(text, 'UTF8'))` do Postgres.
- O worker chama `storage.delete(key)` para cada chave devolvida, depois do commit.
- Executada só com a fila de enriquecimento vazia (laço da §6.5) e no máximo a cada `WORKER_POLL_SECONDS`.

### 6.2 Reserva (`claim_next_audio`; RN-004, RN-005, trava mensal)

```
claim_next_audio(db, now, config):
    if config.stop_at_free_tier and month_characters(db, now) >= config.free_chars_per_month:
        log once per month "audio_free_tier_reached"; commit; return None
    spent_today = subconsulta correlacionada idêntica à do claim_next da E2 (por user_id)
    daily_limit = coalesce(user_settings.daily_cost_limit_usd, DEFAULT_DAILY_COST_LIMIT)
    clip = SELECT audio_clips … OUTER JOIN user_settings
           WHERE status = 'pending' AND spent_today < daily_limit
           ORDER BY queued_at, id LIMIT 1 FOR UPDATE OF audio_clips SKIP LOCKED
    if clip is None: commit; return None
    clip.status = 'generating'; clip.processing_id = uuid7()
    commit
    return ClaimedAudio(clip.id, clip.user_id, clip.processing_id, clip.text)
```

A prioridade do enriquecimento (RN-005) fica no laço: `claim_next_audio` só é chamado depois que `process_next` (E2) não encontrou termo processável. Termo `pending` bloqueado pelo limite do dia também bloqueia o áudio (mesmo limite), então nenhum áudio passa à frente de um termo processável.

### 6.3 Geração (`run_synthesis`; RN-006, RN-007, RN-008)

```
run_synthesis(db, claimed, tts, storage, clock, config) -> SynthesisOutcome:
    attempts = valor atual de clip.attempts
    loop:
        try:
            result = await tts.synthesize(claimed.text)
        except TTSTransientError as e:
            await log_call(claimed, tts, e, chars=None, cost=0)
            attempts += 1
            if attempts >= MAX_AUDIO_ATTEMPTS:
                UPDATE status='failed', attempts, last_error_code=e.code, processing_id=NULL
                    WHERE id AND processing_id = claimed.processing_id
                return FAILED
            UPDATE attempts WHERE id AND processing_id    # persiste o progresso
            await sleep(config.retry_base_seconds * 2 ** (attempts - 1))
            continue
        except TTSConfigError as e:
            await log_call(claimed, tts, e, chars=None, cost=0)
            UPDATE status='pending', processing_id=NULL, last_error_code=e.code WHERE id AND processing_id
            log error "audio_config_error"
            return CONFIG_ERROR                            # o laço pausa a fila de áudio
        month_before = await month_characters(db, clock.now())
        cost = tts_cost(result.characters, month_before, config.free_chars_per_month, config.usd_per_mchar)
        await log_call(claimed, tts, result, chars=result.characters, cost=cost)
        key = storage_key(claimed.user_id, claimed.clip_id)
        await storage.save(key, result.audio)
        updated = UPDATE status='ready', ready_at=now, size_bytes=len(audio), mime_type,
                  processing_id=NULL, last_error_code=NULL
                  WHERE id = clip_id AND processing_id = claimed.processing_id RETURNING id
        commit
        if not updated: await storage.delete(key); return DISCARDED
        return READY
```

`log_call` grava em `provider_call_logs` numa transação própria (§2.3). `result.characters = len(text)` (o que o Google cobra).

### 6.4 Custo real (`domain/audio.tts_cost`; RN-007 ajustada)

```
tts_cost(chars, month_before, free, usd_per_mchar) -> Decimal:
    billable = max(0, month_before + chars - max(free, month_before))
    return (Decimal(billable) * usd_per_mchar / 1_000_000).quantize(Decimal("0.00000001"))
```

Exemplos (free = 900.000, US$ 30/M): `tts_cost(50, 0, …) = 0`; `tts_cost(50, 899.980, …) = 30 × 30/1M = 0,0009`; `tts_cost(50, 950.000, …) = 0,0015`.

### 6.5 Laço do worker (`workers/loop.py`; RN-005)

```
run_worker(session_factory, llm, tts, storage, clock, processing_config, audio_config, stop, poll_seconds, heartbeat_path):
    reset_interrupted (termos) e reset_interrupted_audio (clips)
    heartbeat em paralelo (inalterado)
    last_reconcile = -inf; audio_paused_until = None
    while not stop:
        try:
            if await process_next(...): continue                       # E2
            if monotonic() - last_reconcile >= poll_seconds:
                keys = await reconcile_audio(...); delete files; last_reconcile = monotonic()
            if audio_paused_until is None or clock.now() >= audio_paused_until:
                outcome = await process_next_audio(...)              # claim + run_synthesis
                if outcome == CONFIG_ERROR: audio_paused_until = now + pause;
                elif outcome is not None: continue
        except Exception: log "worker_iteration_failed"
        wait(stop, poll_seconds)
```

`process_next_audio` envolve `claim_next_audio` + `run_synthesis` com o mesmo tratamento de erro inesperado do `process_next` da E2 (sessão nova; o clip volta para `pending` e o erro vai para o log).

- **Ajuste na implementação (T-006/T-007, 2026-12-07):** o erro inesperado também **pausa a fila de áudio** pelo mesmo `TTS_CONFIG_ERROR_PAUSE_SECONDS` (desfecho `UNEXPECTED_ERROR`, ao lado do `CONFIG_ERROR`). Motivo: se o erro vier depois da chamada (ex.: disco sem permissão no `save`), retentar na volta seguinte pagaria a síntese do mesmo clip a cada `WORKER_POLL_SECONDS`. O enriquecimento segue durante a pausa. O tipo `SessionFactory` passou para `application/session.py`, usado pelo worker e por `process_next_audio`.

### 6.6 Próximo cartão provável (`domain/review.plan_session`; RF-009)

```
plan_session(...):
    ... (como hoje) → next_card
    upcoming = None
    if next_card:
        rest = [c for c in candidates if c.id != next_card.id]
        upcoming = escolha do próximo com as mesmas regras sobre `rest` e os mesmos contadores
    return SessionPlan(next_card_id, upcoming_card_id, summary)
```

Implementação: extrair a escolha do próximo cartão para `_pick_next(candidates, counters, settings, now, extend)` e chamá-la duas vezes. `session.py` monta, para o `upcoming_card_id`, o termo e a frase da frente (`load_card_content` + `select_front`) e devolve os `AudioRef` `ready` deles em `upcoming_audio`.

- **Ajuste na implementação (T-010, 2026-12-07):** `_pick_next` usa dois auxiliares internos, `_queues` (filas e corte por limite) e `_choose` (prioridade), para que o `plan_session` monte as filas uma vez só para o cartão e o `summary`. No **desfazer** (`force_card_id`), o cartão mostrado é o restaurado; o próximo provável passa a ser o `next_card_id` do plano (o que seria mostrado sem o desfazer), e não o `upcoming_card_id`. O `upcoming_audio` tem a ordem termo → frente. `get_session`, `grade_card`, `undo_review` e `build_card_view` recebem `voice` (da `AudioConfig`, como no detalhe do termo).

### 6.7 Montagem do `AudioRef` na leitura (`application/audio/lookup.py`; RF-005, RF-006, RF-007)

```
audio_refs(db, user_id, voice, texts):
    normalized = {t: normalize_audio_text(t) for t in texts if normalize_audio_text(t)}
    rows = SELECT id, text_hash, status FROM audio_clips
           WHERE user_id = :u AND voice = :voice AND text_hash IN (hashes)
    by_hash = {row.text_hash: row}
    return {t: AudioRef(ui_status(row.status if row else None), row.id if row else None)
            for t, n in normalized.items() with row = by_hash.get(text_hash(n))}
```

`get_term` chama com o texto do termo, as frases de contexto e as frases (só se o termo tiver enriquecimento); `build_card_view` com o termo, a frase da frente e os exemplos do verso. A voz vem de `AudioConfig` (injetada via `core/container.py`).

### 6.8 Reprodução e autoplay (frontend; RF-005, RF-008, RF-010)

```
audioPlayer.play(url, rate):
    stop() do atual; el.src = url; el.playbackRate = rate; el.preservesPitch = true
    el.currentTime = 0; await el.play()   # rejeição → onError (toque) ou ignorada (autoplay)

useAutoplay(card, side, settings):
    quando side == "front" e card.id muda:
        queue = []
        if settings.autoplay_term and card.term.audio.status == "ready": queue.push(term)
        if settings.autoplay_sentence and card.front?.audio.status == "ready": queue.push(front)
        toca queue[0]; no ended, toca queue[1]
        cancelar ao trocar de cartão ou ao desmontar
```

## 7. Tarefas de Implementação

Em todas as tarefas: `just lint`, `just typecheck` e os testes relevantes passam; tarefas que mudam rotas ou schemas terminam com `just gen-client`. **Nenhum teste chama o Cloud TTS** (`FakeTTSProvider`; o adapter é testado com `httpx.MockTransport` e credencial simulada). Testes que dependem de tempo usam o `FakeClock`.

### 7.1 Sessões de desenvolvimento

A E4 vai num único PR (`feat/F-11-term-audio`). Cada sessão roda numa conversa nova, com a skill `feature-development`, e termina num ponto estável.

| Sessão | Tarefas | Entrega | Leitura inicial |
|---|---|---|---|
| 1 | T-001, T-002 | Domínio do áudio; ports, fakes e adapter de sistema de arquivos | §1.2, §1.5, §2.1, §2.5, §3.1, §6.4, §7 (T-001, T-002); `domain/enrichment.py` (padrões, `day_start_utc`), `ports/llm.py`, `tests/fakes/llm.py` |
| 2 | T-003, T-004 | Adapter do Cloud TTS e configuração; migração `0005` e modelos | §1.3, §2, §3.1–§3.2, §7 (T-003, T-004); `adapters/llm/gemini.py`, `core/{config,container}.py`, `migrations/versions/0004_*.py`, `adapters/db/models/` |
| 3 | T-005 | Reconciliação | §1.4 (mutações), §2.1, §5, §6.1, §7 (T-005); `application/enrichment/process.py` (padrões de transação), `tests/factories.py` |
| 4 | T-006, T-007 | Geração com custo, trava e retentativas; laço do worker (áudio gerado de ponta a ponta) | §5, §6.2–§6.5, §7 (T-006, T-007); `workers/`, `application/enrichment/{process,budget}.py`, `tests/integration/` do worker |
| 5 | T-008, T-009 | Rotas de áudio (servir e retry); `AudioRef` no detalhe do termo + `gen-client` | §4.1–§4.4, §4.8, §6.7, §7 (T-008, T-009); `api/v1/{terms,errors,router}.py`, `application/terms/{get_term,dto}.py`, `tests/api/conftest.py` |
| 6 | T-010, T-011 | Áudio na revisão e `upcoming_audio`; configurações de autoplay + `gen-client` | §4.5–§4.6, §6.6–§6.7, §7 (T-010, T-011); `domain/review.py` (`plan_session`), `application/review/{session,dto}.py`, `application/enrichment/settings*.py` |
| 7 | T-012, T-013, T-015 | Base de áudio no frontend; detalhe do termo; configurações | §2.6, §3.3, §4.1–§4.4, §4.6, §6.8, §7 (T-012, T-013, T-015); `TermDetail.tsx`, `OccurrenceItem.tsx`, `SentenceList.tsx`, `polling.ts`, `SettingsForm.tsx`, `src/test/handlers.ts` |
| 8 | T-014 | Revisão: botões, pré-carregamento e autoplay | §2.6, §3.3, §4.5, §6.8, §7 (T-014); `features/review/*`, `features/audio/*` |
| 9 | T-016, T-017 | Infra de produção, ADRs, FRD e documentação; abertura do PR | §1.2, §1.3, §3.4, §9, §10, §7 (T-016, T-017); `deploy/`, `backend/Dockerfile`, `docs/`, `AGENTS.md` |
| — | T-018 | Produção (operacional, com o usuário) | Após o merge |

**Abertura** (trocando número e tarefas):
> Implemente a sessão *N* do blueprint `docs/term-audio/blueprint-term-audio.md` (T-xxx, T-yyy) com a skill feature-development.

**Encerramento de toda sessão:** `just lint`, `just typecheck` e `just test` verdes (`just gen-client` nas sessões 5 e 6); commit apresentado ao usuário e feito só após aprovação; memória `e4-progress` atualizada (sessão concluída, hash do commit, desvios do blueprint).

**Encerramentos específicos:**
- **Sessão 2**: checagem manual do adapter com a credencial local (`~/.config/vocab/gcp-tts.json`): sintetizar 1 texto e ouvir o arquivo (dentro da franquia).
- **Sessão 4**: `just dev-worker` com o banco local (9 termos): conferir os clips `ready`, os arquivos em `backend/.data/audio/` e os registros em `provider_call_logs` com custo zero; editar uma frase e ver o áudio antigo sumir e o novo surgir.
- **Sessão 7**: conferência no navegador (detalhe: tocar, tartaruga, estado "gerando" após editar uma frase).
- **Sessão 8**: uma rodada de revisão no celular pela rede local (frente e verso, pré-carregamento, autoplay ligado e desligado; Safari no iOS se disponível).
- **Sessão 9**: abertura do PR (sem rodapé de IA) após aprovação do usuário.

**Tarefas operacionais (fora das sessões):**
- **Antes da sessão 2**: credencial local já criada em 2026-12-07 (`~/.config/vocab/gcp-tts.json`, service account `vocab-tts`).
- **Antes do merge (T-018)**: copiar o JSON da service account para `/opt/vocab/deploy/secrets/gcp_tts_credentials` na VPS (`chmod 600`, dono `deploy`) e acrescentar as variáveis no `.env` da VPS, conforme o runbook da T-016.

### 7.2 Fase A — Domínio e ports

#### T-001 — Domínio do áudio

- **O que**: `app/domain/audio.py` com `AudioStatus`, `AudioUiStatus`, `MAX_AUDIO_ATTEMPTS`, `normalize_audio_text`, `text_hash`, `storage_key`, `ui_status`, `month_start_utc`, `tts_cost`, `AudioConfig` (§3.1, §6.4). Renomear `LLMOperation` → `ProviderOperation` + `SYNTHESIZE_SPEECH` em `domain/enrichment.py` e atualizar os usos (sem mudar o banco ainda: o CHECK novo vem na T-004; até lá nenhum código grava `synthesize_speech`).
- **Onde**: `backend/app/domain/audio.py`, `backend/app/domain/enrichment.py` e usos (`application/enrichment/process.py`, `adapters/db/models/provider_call_log.py`, testes); `backend/tests/unit/test_audio_domain.py`.
- **Dependências**: —
- **Critério de aceite**: RN-002 (normalização e hash), RN-007 ajustada (custo), mapeamento de estados da §4.1.
- **Testes**: unitários — `normalize_audio_text` (espaços nas pontas removidos; espaços internos, maiúsculas e pontuação preservados; vazio/só espaços → `None`); `text_hash` estável e diferente para textos que diferem em maiúscula; `storage_key`; `ui_status` para `None`/cada status; `month_start_utc` (01/12 às 02:59 UTC ainda é novembro em Brasília; 03:00 UTC é dezembro); `tts_cost` (dentro, cruzando e acima da franquia; `month_before` já acima; franquia zero; quantização).
- **Complexidade**: Média.

#### T-002 — Ports, fakes e armazenamento em disco

- **O que**: `ports/tts.py` e `ports/audio_storage.py` (§3.1); `adapters/storage/filesystem.py` (gravação atômica, criação de diretório, `delete` tolerante, `file_path`); `tests/fakes/tts.py` (`FakeTTSProvider` com fila de respostas/erros e registro de chamadas) e `tests/fakes/audio_storage.py`.
- **Onde**: arquivos citados; `backend/tests/unit/test_filesystem_audio_storage.py`.
- **Dependências**: T-001.
- **Critério de aceite**: RN-008 (arquivo guardado e lido); nenhum arquivo `.tmp` restante após `save`.
- **Testes**: unitários (com `tmp_path`) — `save` cria `user_id/`; sobrescrita atômica; `file_path` de inexistente → `None`; `delete` de inexistente não falha; chaves com `..` recusadas (`ValueError`), para nunca sair do diretório base.
- **Complexidade**: Média.

### 7.3 Fase B — Provedor e persistência

#### T-003 — Adapter do Cloud TTS e configuração

- **O que**: `adapters/tts/google_cloud.py` (§3.1, §1.3); variáveis da §2.5 em `core/config.py`; `get_audio_config`, `get_audio_storage`, `get_tts_provider` em `core/container.py`; `google-auth` como dependência direta (`uv lock`); `.env.example` e `.gitignore` (`.data/`).
- **Onde**: arquivos citados; `backend/tests/unit/test_google_cloud_tts.py`.
- **Dependências**: T-002.
- **Critério de aceite**: RN-003 (voz e idioma da configuração na requisição), RN-006 (classificação dos erros).
- **Testes**: unitários com `httpx.MockTransport` e credencial simulada (token fixo injetado) — corpo da requisição (texto, `languageCode`, `name`, `MP3`), header `Authorization`; 200 → `TTSResult` com áudio decodificado do base64, `characters = len(text)`; 429/500/503/504, timeout e erro de transporte → `TTSTransientError`; 400/401/403 → `TTSConfigError`; arquivo de credencial ausente → `TTSConfigError("credentials_missing")`; token renovado quando expirado. Configuração: valores padrão e leitura de `GCP_TTS_CREDENTIALS_FILE` vazio como `None`.
- **Complexidade**: Média.

#### T-004 — Modelos ORM e migração `0005_audio`

- **O que**: `adapters/db/models/audio_clip.py`; colunas novas em `user_settings` e `provider_call_logs` (§2.2–§2.3); migração da §2.4.
- **Onde**: arquivos citados; `backend/tests/integration/test_migrations.py`; `backend/tests/integration/test_audio_clip_model.py`; `tests/factories.py` (`make_audio_clip`).
- **Dependências**: T-001.
- **Critério de aceite**: `alembic upgrade head` e `downgrade -1` funcionam; modelo e migração sem diferença no autogenerate.
- **Testes**: integração — unicidade (`user_id`, `voice`, `text_hash`) recusa duplicata e aceita o mesmo texto para outro usuário ou outra voz; CHECKs de `status` e `attempts`; `ON DELETE CASCADE` ao excluir o usuário; CHECK de `operation` aceita `synthesize_speech`; padrões `false` dos autoplay; índice parcial existe.
- **Complexidade**: Média.

### 7.4 Fase C — Worker

#### T-005 — Reconciliação

- **O que**: `application/audio/reconcile.py` (§6.1).
- **Onde**: arquivo citado; `backend/tests/integration/test_audio_reconcile.py`.
- **Dependências**: T-004.
- **Critério de aceite**: RF-001, RF-002, RF-003, RF-011, RN-001, RN-002 e os edge cases "mesma frase em dois lugares", "reprocessamento", "termo `failed`/`unrecognized`".
- **Testes**: integração — termo com enriquecimento gera clips para termo, frases da IA, frases próprias e contextos; termo sem enriquecimento (pending de primeira vez, `failed` sem enriquecimento, `unrecognized`) não gera; termo reprocessando/`failed` com enriquecimento mantém os clips; ocorrência sem frase ignorada; texto com espaços nas pontas = mesmo clip; mesma frase em dois termos e como contexto + própria → um clip; segunda execução não insere nada (idempotência); frase própria editada → clip antigo removido e novo inserido; frase excluída, ocorrência excluída, termo excluído, frases da IA trocadas por `apply_result` → removidos; fusão (ocorrências e frases movidas, absorvido excluído) → textos do absorvido seguem se ainda existirem no alvo; troca de voz → todos removidos e reinseridos; chaves devolvidas só dos `ready`; isolamento entre usuários; hash do SQL = hash do Python (texto com acentos e aspas curvas).
- **Complexidade**: Alta.

#### T-006 — Reserva, geração, custo e trava mensal

- **O que**: `application/audio/{usage,process}.py` (§6.2–§6.4), incluindo `reset_interrupted_audio` e `process_next_audio`.
- **Onde**: arquivos citados; `backend/tests/integration/test_audio_process.py`.
- **Dependências**: T-002, T-004.
- **Critério de aceite**: RN-004 (inclusive a trava mensal), RN-005 (ordem `queued_at`), RN-006, RN-007, RN-008; edge cases "TTS fora do ar", "limite diário atingido", "texto muito longo".
- **Testes**: integração com `FakeTTSProvider`, `InMemoryAudioStorage` e `FakeClock` (`retry_base_seconds = 0`) — reserva na ordem de entrada; limite do dia atingido (gasto do enriquecimento + áudio) → nada reservado; limite zero → nada; trava mensal: caracteres do mês ≥ franquia → nada; com `stop_at_free_tier=false` → reserva e registra custo de tabela; virada do mês libera; sucesso → `ready`, arquivo salvo, log com `input_characters`, custo zero dentro da franquia e proporcional ao cruzar; 2 falhas transitórias + sucesso → `ready` com 3 logs; 3 falhas → `failed` com `last_error_code`; erro de configuração → `pending`, `attempts` inalterado, resultado `CONFIG_ERROR`; clip removido durante a chamada → arquivo apagado e nada gravado; `reset_interrupted_audio` devolve `generating` para `pending`; log de áudio não afeta `avg_cost_per_term`.
- **Complexidade**: Alta.

#### T-007 — Laço do worker

- **O que**: `workers/loop.py` (§6.5), `workers/__main__.py` (monta TTS, storage, configs; aviso de credencial ausente), adaptação de `workers/enrichment.py` (mantém `process_next`/`reset_interrupted`; o laço sai dele).
- **Onde**: arquivos citados; testes do worker existentes (`tests/integration/test_enrichment_worker.py`) adaptados ao laço novo, mais `tests/integration/test_worker_loop.py`.
- **Dependências**: T-003, T-005, T-006.
- **Critério de aceite**: RN-005 (enriquecimento antes do áudio); edge cases "captura nova durante o backlog" e "áudio consumiu o saldo antes de uma captura".
- **Testes**: integração com fakes — termo `pending` e clips `pending`: o termo é processado primeiro; termo capturado entre dois áudios é processado antes do áudio seguinte; termo bloqueado pelo limite → áudio também não anda; reconciliação respeita o intervalo; erro de configuração pausa só o áudio (o enriquecimento continua) e retoma depois da pausa (`FakeClock`); erro inesperado no áudio devolve o clip para `pending` e o laço segue; parada no `stop` termina o item em curso; heartbeat inalterado.
- **Complexidade**: Média.

### 7.5 Fase D — API

#### T-008 — Servir o áudio e "Gerar áudio de novo"

- **O que**: `application/audio/{serve,retry,errors}.py`; `api/v1/audio.py`, `schemas/audio.py`; erros na §4.8; registro no `router.py`.
- **Onde**: arquivos citados; `backend/tests/api/test_audio_api.py`.
- **Dependências**: T-004, T-006.
- **Critério de aceite**: RF-004, RN-008, RN-009; edge cases "retry com limite atingido" e "arquivo não carrega".
- **Testes**: API (storage em `tmp_path` via override de `get_audio_storage`) — 200 com `audio/mpeg`, `Cache-Control` e bytes; `Range: bytes=0-1` → 206; sem sessão → 401; clip de outro usuário → 404; clip `pending`/`failed` → 404; arquivo ausente → 404 e clip volta a `pending`; retry: `failed` → 200 `generating` (`attempts = 0`, `queued_at` novo); não `failed` → 409 `audio_not_failed`; limite atingido → 409 `daily_limit_reached` com `spent`/`limit`; de outro usuário → 404.
- **Complexidade**: Média.

#### T-009 — `AudioRef` no detalhe do termo

- **O que**: `application/audio/lookup.py` (§6.7); `TermDetail.audio`, `OccurrenceView.context_audio`, `SentenceView.audio` em `dto.py`/`get_term.py`; schemas em `schemas/terms.py`; `AudioConfig` injetada; `just gen-client`.
- **Onde**: arquivos citados; `backend/tests/api/test_terms_audio.py`; `backend/tests/integration/test_audio_lookup.py`.
- **Dependências**: T-004.
- **Critério de aceite**: RF-005, RF-006 (termos sem enriquecimento sem áudio).
- **Testes**: integração — `audio_refs` mapeia sem linha/`pending`/`generating`/`failed`/`ready`; ignora clips de outra voz e de outro usuário; uma única consulta. API — detalhe de termo `ready` com e sem clips; termo sem enriquecimento → `null`; ocorrência sem frase → `context_audio = null`; frase com espaços nas pontas encontra o clip.
- **Complexidade**: Média.

#### T-010 — Áudio na revisão e próximo cartão provável

- **O que**: `SessionPlan.upcoming_card_id` com `_pick_next` (§6.6); `TermRefView.audio`, `FrontView.audio`, `ExampleView.audio`, `ReviewSessionView.upcoming_audio` (§4.5); schemas em `schemas/review.py`; `just gen-client`.
- **Onde**: `domain/review.py`, `application/review/{session,dto}.py`, `api/v1/schemas/review.py`; `tests/unit/test_review_session.py` (acréscimos), `tests/api/test_review_audio.py`.
- **Dependências**: T-009.
- **Critério de aceite**: RF-007, RF-009.
- **Testes**: unitários — `upcoming_card_id` é o que seria escolhido sem o atual; `None` com um único cartão; não altera `next_card_id` nem o `summary` (testes da E3 continuam verdes). API — sessão com `term.audio`, `front.audio` e `examples[].audio`; `upcoming_audio` com os `ready` do próximo cartão; vazio sem próximo; nota e desfazer devolvem os mesmos campos.
- **Complexidade**: Média.

#### T-011 — Configurações de autoplay (backend)

- **O que**: `autoplay_term` e `autoplay_sentence` em `application/enrichment/settings*.py`, `api/v1/settings.py`, `schemas/settings.py`; `just gen-client`.
- **Onde**: arquivos citados; `backend/tests/api/test_settings_api.py` (acréscimos).
- **Dependências**: T-004.
- **Critério de aceite**: RF-010 (padrão desligado; persistência por usuário, RN-009).
- **Testes**: API — GET padrão `false`/`false`; PUT liga cada um; PUT sem os campos mantém; tipo inválido → 422; `updated_at` atualizado (fix do PR #21); isolamento entre usuários.
- **Complexidade**: Baixa.

- **Ajuste na implementação (T-010/T-011, 2026-12-07):** os testes da T-011 ficaram no arquivo existente `tests/api/test_settings.py` (não há `test_settings_api.py`). No PUT, `autoplay_term`/`autoplay_sentence` com `null` explícito mantêm o valor salvo, como os campos ausentes. Os dados de teste do frontend (`features/review/test-data.ts`, `ReviewSession.test.tsx`, `SettingsForm.test.tsx`, `src/test/handlers.ts`) ganharam os campos novos (`audio` como `generating`, `upcoming_audio: []`, autoplay desligado) só para o `typecheck`; os componentes ficam para as sessões 7 e 8.

### 7.6 Fase E — Frontend

#### T-012 — Base de áudio no frontend

- **O que**: `features/audio/{audio-player.ts, audio-url.ts, AudioButton.tsx, SentenceAudio.tsx, prefetch.ts}` (§3.3, §6.8).
- **Onde**: arquivos citados; testes `audio-player.test.ts`, `AudioButton.test.tsx`, `prefetch.test.ts`.
- **Dependências**: T-009 (tipo `AudioRefOut` no client gerado).
- **Critério de aceite**: RF-005 (estados, um áudio por vez, tocar de novo recomeça), RF-008 (0,75× com `preservesPitch`).
- **Testes**: Vitest (com `HTMLMediaElement.prototype.play/pause` simulados) — tocar outro interrompe o atual; tocar de novo volta a 0; `slow` define `playbackRate = 0.75` e `preservesPitch = true`; botão `generating`/`failed` desativado com o rótulo; `ready` chama o player com a URL; clique não propaga; erro de reprodução → mensagem; `prefetchAudio` busca só `ready` e uma vez por URL.
- **Complexidade**: Média.

#### T-013 — Detalhe do termo

- **O que**: botões no termo, nas frases de contexto e nas frases (IA e próprias); `RetryAudioButton` + `useRetryAudio`; refetch enquanto houver `generating` (§3.3).
- **Onde**: `features/terms/{TermDetail,OccurrenceItem}.tsx`, `features/enrichment/SentenceList.tsx`, `features/audio/{RetryAudioButton.tsx,useRetryAudio.ts}`; testes `TermDetail.test.tsx`, `SentenceList.test.tsx`, `OccurrenceItem.test.tsx` (acréscimos); `src/test/handlers.ts`, `features/terms/test-data.ts`.
- **Dependências**: T-008, T-009, T-012.
- **Critério de aceite**: RF-004, RF-006; edge cases "retry com limite atingido" e "frase editada → gerando".
- **Testes**: Vitest + MSW — botões presentes com enriquecimento e ausentes sem; tartaruga só nas frases; `failed` mostra "Gerar áudio de novo" e, ao clicar, chama o retry e recarrega; 409 `daily_limit_reached` mostra a mensagem; com algum `generating`, a consulta é refeita (timers falsos) e para quando tudo fica `ready`.
- **Complexidade**: Média.

- **Ajuste na implementação (T-012/T-013, 2026-12-07):** o player é criado por `createAudioPlayer(createElement)` (o singleton `audioPlayer` usa `new Audio()`; a fábrica permite testar sem o singleton); `play(url, {rate, onEnded, onError})` também ajusta o `defaultPlaybackRate`, porque trocar o `src` recarrega o elemento e devolve o `playbackRate` a esse valor; `onError` é chamado uma vez só (o `error` do elemento e a rejeição do `play()` podem chegar juntos) e nunca quando outro áudio interrompe o atual. `AudioButton` com `audio = null` não renderiza; o rótulo acessível é sempre a ação ("Ouvir: give up") e o motivo da desativação vai no `title` (descrição acessível). O botão desativado usa `aria-disabled`, não `disabled`: o `Button` do shadcn tem `disabled:pointer-events-none`, que bloqueia o hover (o `title` não aparece no desktop) e no celular o `title` nunca aparece; por isso o toque no botão desativado mostra o motivo num toast (sem tocar nem propagar), atendendo à RF-005 e ao critério de aceite 7 também na revisão. O `prefetchAudio` tira a URL do conjunto quando a busca falha (nova tentativa na próxima chamada) e expõe `resetPrefetchedAudio()` para os testes. As frases de contexto têm os botões também na lista "Frases" (onde já aparecem com o selo "sua frase de contexto"), além da ocorrência, porque a RF-005 pede o botão em cada texto com áudio exibido. O retry com limite atingido mostra a mensagem existente de `daily_limit_reached` (`messageFor`: "Limite diário de IA atingido (US$ …). O enriquecimento volta amanhã ou ao aumentar o limite."), não o texto literal da §2.6; `audio_not_failed`/`audio_not_found` no retry mostram a mensagem de dado desatualizado e recarregam o detalhe. A seção "Áudio" das configurações usa `<input type="checkbox" role="switch">` (não há `Switch` do shadcn no projeto).

#### T-014 — Revisão: botões, pré-carregamento e autoplay

- **O que**: `CardFront`/`CardBack` com os botões (§3.3); `ReviewSession` com `prefetchAudio` do cartão atual e de `upcoming_audio`, `useAutoplay`, `audioPlayer.stop()` ao trocar de cartão.
- **Onde**: `features/review/{CardFront,CardBack,ReviewSession}.tsx`, `features/audio/useAutoplay.ts`; testes `ReviewSession.test.tsx`, `useAutoplay.test.ts`; `features/review/test-data.ts`.
- **Dependências**: T-010, T-011, T-012.
- **Critério de aceite**: RF-007, RF-009, RF-010; edge case "navegador bloqueia autoplay".
- **Testes**: Vitest — botões na frente e no verso; tocar um botão não revela o verso; teclas 1–4/espaço continuam funcionando; prefetch chamado com os áudios do cartão e de `upcoming_audio` a cada resposta; autoplay: desligado não toca; só termo; só frase; os dois em sequência (`ended`); áudio `generating` é pulado; `play()` rejeitado não gera mensagem; trocar de cartão interrompe; verso não dispara autoplay.
- **Complexidade**: Alta.

- **Ajuste na implementação (T-014, 2026-12-07):** a frente deixou de ser um `<button>` inteiro (botões de áudio não podem ficar dentro de outro botão): o cartão é um `div` e o botão que revela o verso o cobre por baixo (`absolute inset-0`, rótulo "Toque para ver o verso"), com os botões de áudio posicionados acima dele. O `AudioButton` cancela o `mousedown` para não pegar o foco no clique, assim o espaço continua revelando o verso (o critério "os botões não pegam o foco do atalho"); vale também no detalhe. O `useAutoplay` recebe `{cardKey, revealed, term, front, settings}` (o `cardKey` de `useReviewSession`, que passou a ser devolvido, inclui a versão) e toca uma vez por cartão quando a frente aparece; espera as configurações carregarem (`GET /settings` na tela da revisão), revelar o verso não cancela nem repete a sequência, e trocar de cartão a cancela; o `audioPlayer.stop()` na troca de cartão (e ao sair da tela) fica no `ReviewSession`. `ReviewSessionData` ganhou `upcoming_audio`. O `src/test/handlers.ts` ganhou `defaultSettings()` e handlers padrão para `GET /settings` e `GET /audio/{clip_id}` (a revisão consulta os dois). Os testes dos botões no cartão ficaram em `ReviewSession.test.tsx`.

#### T-015 — Configurações: seção "Áudio"

- **O que**: dois interruptores e o texto de ajuda (§2.6) em `SettingsForm.tsx`.
- **Onde**: `features/settings/SettingsForm.tsx`, `SettingsForm.test.tsx`.
- **Dependências**: T-011.
- **Critério de aceite**: RF-010 (padrão desligado; salva).
- **Testes**: Vitest + MSW — valores carregados; alternar e salvar envia os campos; mensagem de sucesso da tela existente.
- **Complexidade**: Baixa.

### 7.7 Fase F — Infra, documentação e produção

#### T-016 — Infra de produção

- **O que**: `backend/Dockerfile` (`/data/audio` do usuário `app`); `deploy/compose.prod.yaml` (volume `audio_data`, montagens rw no `worker` e `ro` na `api`, segredo `gcp_tts_credentials` só no `worker`); `deploy/README.md` (seção "Áudio (E4)": criar o segredo, variáveis no `.env` da VPS, consulta de acompanhamento `SELECT status, count(*) FROM audio_clips GROUP BY 1`, caracteres do mês em `provider_call_logs`, volume fora do backup e como regerar); `.env.example` conferido.
- **Onde**: arquivos citados.
- **Dependências**: T-003, T-007.
- **Critério de aceite**: `docker compose -f deploy/compose.prod.yaml config` válido; imagem constrói; container `worker` escreve em `/data/audio` e `api` só lê (teste manual local com `docker compose` de produção apontando para o banco local, se viável, ou conferência do `docker run --rm … ls -ld /data/audio`).
- **Testes**: verificação manual descrita.
- **Complexidade**: Média.

#### T-017 — Documentação

- **O que**:
  - ADR `0017-tts-google-cloud-chirp3.md` (Cloud TTS, voz Achird, service account, franquia mensal confirmada no catálogo, custo real e trava mensal; alternativas: Gemini 3.8 Flash-Lite TTS — voz mais natural na avaliação, sem franquia, preço sobe em 2027 —, Neural2 — legado —, geração sob demanda — evolução para muitos usuários).
  - ADR `0018-audio-storage-vps-volume.md` (volume na VPS servido pela API com a sessão; desvio do overview §8; MinIO descartado — arquivado; R2 + URLs assinadas como caminho de migração quando houver arquivos grandes como vídeos da F-17; volume fora do backup, regerável).
  - ADR 0014: nota "Atualização (E4)" sobre `audio_clips` como segundo item de fila e a reconciliação.
  - `docs/adr/README.md`; `AGENTS.md` (tabela de decisões com 0017 e 0018; "Onde cada coisa vive": `adapters/tts/`, `adapters/storage/`).
  - FRD (`frd-term-audio.md`): ajustes da §1.6 (RN-001, RF-002, RN-004, RN-007, RN-009, §9, §11 resolvidas) com nota de versão.
  - `docs/project-overview.md`: F-11 implementada; §8 (armazenamento: volume na VPS, R2 futuro); `AudioClip` no modelo; q3 (parte de arquivos resolvida); `docs/delivery-plan.md` (E4 concluída, após a T-018).
- **Onde**: arquivos citados.
- **Dependências**: T-001–T-016.
- **Critério de aceite**: documentação coerente com o código; links válidos.
- **Testes**: —
- **Complexidade**: Média.

#### T-018 — Deploy e validação em produção (operacional, com o usuário)

- **O que**: criar o segredo e as variáveis na VPS (runbook da T-016); merge (deploy automático); acompanhar o backlog (~3.000 textos, ~1 h, custo zero; conferir `provider_call_logs` e a contagem do mês); validar os critérios de aceite da §1.6 no celular (iOS/Android disponíveis), incluindo pré-carregamento e autoplay; checar a cobrança no console do Google (Faturamento → Relatórios, SKU `F977-2280-6F1B`, valor zero) após 1–2 dias.
- **Onde**: produção.
- **Dependências**: T-001–T-017.
- **Critério de aceite**: critérios de aceite da §1.6 verificados em produção.
- **Testes**: verificação manual.
- **Complexidade**: Baixa.

### 7.8 Grafo de dependências

```
T-001 → T-002 → T-003
T-001 → T-004 → T-005
T-002, T-004 → T-006
T-003, T-005, T-006 → T-007
T-004, T-006 → T-008
T-004 → T-009 → T-010
T-004 → T-011
T-009 → T-012 ; T-008, T-009, T-012 → T-013
T-010, T-011, T-012 → T-014 ; T-011 → T-015
T-003, T-007 → T-016
T-001..T-016 → T-017 → merge → T-018
```

## 8. Matriz de Rastreabilidade

### 8.1 Requisitos → tarefas

| Requisito | Tarefas |
|---|---|
| RF-001 | T-005, T-007 |
| RF-002 | T-005, T-007 |
| RF-003 | T-005, T-006, T-007, T-018 |
| RF-004 | T-008, T-013 |
| RF-005 | T-001, T-009, T-012, T-013, T-014 |
| RF-006 | T-009, T-013 |
| RF-007 | T-010, T-014 |
| RF-008 | T-012, T-013, T-014 |
| RF-009 | T-010, T-012, T-014 |
| RF-010 | T-011, T-014, T-015 |
| RF-011 | T-002, T-005, T-006, T-007 |
| RN-001 | T-005, T-009 |
| RN-002 | T-001, T-004, T-005, T-009 |
| RN-003 | T-003, T-016 |
| RN-004 | T-006, T-007, T-008 |
| RN-005 | T-006, T-007 |
| RN-006 | T-003, T-006, T-007 |
| RN-007 | T-001, T-004, T-006 |
| RN-008 | T-002, T-006, T-008 |
| RN-009 | T-004, T-008, T-009, T-011 |
| Critérios de aceite 1–9 | T-018 (2 cumprido no blueprint) |

### 8.2 Edge cases → tratamento

| Cenário | Tratamento | Tarefas |
|---|---|---|
| TTS fora do ar | 3 tentativas com espera crescente, depois `failed`; botão "Não foi possível gerar o áudio" e "Gerar áudio de novo" | T-003, T-006, T-012, T-013 |
| Limite diário atingido | Reserva filtrada pelo gasto do dia; clips ficam `pending` ("gerando") | T-006 |
| Retry com limite atingido | 409 `daily_limit_reached`; mensagem da E2 | T-008, T-013 |
| Captura durante o backlog | Laço tenta o enriquecimento antes de cada áudio; clips novos entram no fim (`queued_at`) | T-005, T-007 |
| Áudio consumiu o saldo antes de uma captura | Mesmo limite; termo espera o dia seguinte (raro com custo real zero na franquia) | T-006, T-007 |
| Frase editada enquanto o áudio antigo toca | A reprodução segue (arquivo já baixado/em cache); o detalhe recarregado mostra "gerando"; reconciliação remove o antigo | T-005, T-012, T-013 |
| Mesma frase em dois termos / duas vezes | Unicidade por (usuário, voz, hash) | T-004, T-005 |
| Arquivo não carrega (rede) | Erro do player → "Não foi possível tocar o áudio."; novo toque tenta de novo | T-012 |
| Arquivo sumiu do disco | 404 e clip volta a `pending` (regerado) | T-008 |
| Navegador bloqueia autoplay | `play()` rejeitado ignorado | T-014 |
| Reprocessamento | Termo mantém o enriquecimento: clips seguem; frases da IA trocadas → antigas removidas, novas inseridas | T-005 |
| Termo `failed` sem nunca ter ficado `ready` ou `unrecognized` | Sem enriquecimento: fora do conjunto desejado; `audio = null` no detalhe (sem botões) | T-005, T-009, T-013 |
| Texto muito longo (contexto de 1.000 caracteres) | Abaixo do limite de 5.000 bytes do TTS; custo proporcional (dentro da franquia: zero) | T-003, T-006 |
| Credencial ausente ou inválida | `TTSConfigError`: clip fica `pending`, fila de áudio pausa 10 min, enriquecimento segue | T-003, T-006, T-007 |
| Franquia mensal atingida | Trava: nenhuma reserva até o mês seguinte; clips "gerando" | T-006 |
| Troca de voz (`TTS_VOICE`) | Reconciliação remove os da voz antiga e enfileira os da nova | T-005 |
| Áudio de outro usuário | 404 (busca por `id` e `user_id`) | T-008 |

### 8.3 Autovalidação (Fase 4)

- **Rastreabilidade**: todos os RF-001–RF-011 e RN-001–RN-009 têm tarefa; critérios de aceite na T-018.
- **Modelos**: os campos da §5.2 do FRD estão em `audio_clips` (texto, voz, estado, tentativas, arquivo — formato e tamanho; duração dispensada, §1.2 —, datas `queued_at`/`ready_at`); configurações da §5.1 em `user_settings`; estados da §6 do FRD mapeados na §5.1 (gerando interno = `pending`/`generating`/sem linha).
- **Lógica × regras**: §6.2 implementa RN-004/RN-005 (mesmo limite, enriquecimento antes); §6.3 implementa RN-006 (3 tentativas, configuração sem gastar tentativa); §6.4 implementa a RN-007 ajustada; §6.1 implementa RN-001 ajustada e RN-002.
- **Edge cases**: todos os da §7 do FRD na §8.2, mais os técnicos (arquivo ausente, credencial, trava, troca de voz).
- **Dependências**: grafo sem ciclos; toda tarefa de uma sessão depende só de tarefas da mesma sessão ou de anteriores (T-008 depende de T-006, sessão 4 < 5; T-013 de T-008, sessão 5 < 7; T-014 de T-010/T-011, sessão 6 < 8).
- **Sessões**: no máximo uma tarefa Alta por sessão (sessões 3, 4 e 8); contratos da API (`gen-client`) fecham nas sessões 5 e 6, antes do frontend (7 e 8).
- **Tarefas não esquecidas**: migração (T-004), configuração e `.env.example` (T-003, T-016), dependência `google-auth` (T-003), `.gitignore` (T-003), Dockerfile e compose (T-016), runbook (T-016), ADRs, FRD, overview, AGENTS e delivery-plan (T-017), segredo na VPS (operacional, T-018). CI: sem mudança (os testes não precisam de credencial nem de rede).

## 9. Riscos e Pontos de Atenção

- **Franquia por conta de faturamento**: a trava conta só as chamadas do app. Outro uso de Chirp 3 HD na mesma conta consumiria a mesma franquia; a margem de 100 mil caracteres absorve pouco. O mês do Google pode não coincidir com o de Brasília (por isso a folga).
- **Mudança de preço ou de franquia**: o Google pode alterar a franquia com aviso. Preço e franquia ficam em variáveis de ambiente; o alerta de orçamento no console (opcional) é uma segunda proteção.
- **Token da service account**: o refresh é síncrono (biblioteca `google-auth`), feito em thread; o token dura ~1 h. Falha no refresh é tratada como erro de configuração (pausa) se for credencial inválida, ou transitória se for rede.
- **Safari no iOS**: exige `Range` (atendido pelo `FileResponse`) e restringe `play()` sem gesto do usuário: o autoplay pode não tocar no primeiro cartão até um toque na página (comportamento aceito no FRD). `preservesPitch` é suportado nas versões atuais; conferir na T-018.
- **Pré-carregamento pelo cache HTTP**: depende do navegador reaproveitar a resposta do `fetch` no `<audio>` (mesma URL, `Cache-Control: private, immutable`). Se o Safari não reaproveitar, alternativa: manter elementos `Audio` com `preload="auto"` para os áudios do cartão atual e do próximo. A sessão 8 verifica no celular.
- **Reconciliação a cada ciclo ocioso**: consulta sobre todos os textos de todos os usuários. Com um usuário e poucos milhares de textos, milissegundos; com muitos usuários, passaria a ser por usuário/termo alterado.
- **Latência da revisão**: `upcoming_card_id` executa a escolha do próximo cartão duas vezes e carrega o conteúdo de mais um cartão por resposta; o orçamento de < 300 ms da E3 deve ser conferido no log `review_graded` na T-018.
- **Arquivos órfãos**: queda entre o commit e a remoção do arquivo deixa arquivos sem linha (bytes desprezíveis). Sem varredura automática nesta entrega.
- **Volume fora do backup**: perda da VPS perde os áudios; a reconciliação e a autocorreção regeram (dentro da franquia, ~1 h).
- **Deploy**: a migração `0005` roda antes; a API nova serve `audio: generating` até o worker novo gerar. Se o segredo do TTS faltar, o worker sobe (enriquecimento normal) e só a fila de áudio pausa, com log de erro.

## 10. Fora do Escopo Técnico

| Item | Motivo |
|---|---|
| Geração sob demanda (no primeiro toque) | Decidido: automática; sob demanda fica como evolução para muitos usuários (ADR 0017) |
| Object storage (R2/S3) e URLs assinadas | Volume na VPS basta; R2 é o caminho de migração (ADR 0018) |
| Varredura de arquivos órfãos no disco | Volume desprezível; possível tarefa futura |
| Duração do áudio | Nenhuma tela usa |
| Reserva de saldo para o enriquecimento | FRD §11.1 resolvida: sem reserva |
| Escolha de voz/sotaque pelo usuário; velocidades além de 1× e 0,75×; reprodução lenta do termo | Fora do escopo do FRD (q7 resolvida) |
| Troca de voz sem perder os áudios existentes | Voz fixa; mudar `TTS_VOICE` regera tudo (dentro da trava mensal). Melhoria futura registrada em [`ideas.md`, I-06](../ideas.md#i-06--troca-da-voz-do-áudio) |
| Áudio na lista de termos, em definições, traduções e colocações | Fora do escopo do FRD |
| Exercício de escuta (F-08 nível 2), cartão de pronúncia (F-09), gravação e shadowing (F-10) | Entregas futuras |
| Lacuna, progressão e notas automáticas (F-08, q9) | Em espera, depois do áudio |
| Exportação JSON/Anki (F-14) | Fim do MVP |
| Cache offline de áudio no service worker | Offline fora do escopo (q12); AGENTS proíbe cache de `/api/*` no SW |
| Edição de frases da IA | Não existe na API; a reconciliação cobriria se um dia existir |
| Polimento visual | Repaginação adiada |
| Testes E2E com Playwright | Adiados desde a E1 |
