# Blueprint Técnico — Revisão com repetição espaçada (E3)

> Entrega **E3** (F-06 repetição espaçada, F-07 classificação por domínio, F-08 exercício de reconhecimento). Documento autocontido; derivado do [FRD](frd-spaced-repetition.md), resumido na seção 1.6. Fases 1–4 aprovadas pelo usuário em 2026-12-05.

## 1. Contexto

### 1.1 O que a funcionalidade resolve

Na E2, cada termo ganhou sentidos, IPA e frases de exemplo, mas nada garante que o usuário volte a eles. Na E3, cada termo enriquecido vira um **cartão de significado**, revisado numa sessão diária curta no celular: a frente mostra o termo numa frase, o verso mostra o sentido daquela frase, e o usuário se autoavalia (Again, Hard, Good, Easy). O algoritmo **FSRS** decide quando cada cartão volta. Cada termo ganha um **estado de domínio** (novo, aprendendo, em revisão, dominado, problemático), visível na lista e no detalhe com barras de força. A revisão passa a ser a tela inicial. A E2 muda num ponto: cada frase de exemplo da IA passa a indicar o sentido que usa, e os termos antigos são reprocessados uma vez.

Telas mobile-first com os componentes atuais, sem polimento visual (a repaginação vem depois da E3).

### 1.2 Decisões tomadas no blueprint

| Decisão | Escolha | Motivo |
|---|---|---|
| Biblioteca FSRS | `fsrs` 6.3.4 (implementação oficial em Python), `fsrs>=6.3.4,<7`, isolada atrás do port `Scheduler` | Overview §10.2; lib pura, com tipos (`py.typed`) |
| Estado "novo" | Controlado pelo app: `reps = 0` | A lib não tem estado novo: o cartão nasce em `Learning`, passo 0, sem estabilidade |
| Fuzz | Fuzz da lib desligado; fuzz próprio com `random.Random(seed)`, semente `"{card_id}:{reps}"`, usando as faixas `fsrs.scheduler.FUZZ_RANGES` | A lib sorteia com `random()` global: a prévia do botão divergiria do intervalo gravado. Com a semente, prévia = resultado (como no Anki) |
| Montagem da sessão | Sem estado no servidor: cada resposta (sessão, nota, desfazer) recalcula a sessão a partir do banco e devolve o próximo cartão completo (frente, verso, prévia) | Passos de 10 min, virada do dia, mudança de limites e "fechar o app e continuar" saem de graça; uma ida ao servidor por cartão, sem tela de carregamento |
| Estado de domínio | Derivado na leitura (Python para exibição, `CASE` equivalente no SQL para o filtro), nunca gravado | Mudar um limiar reclassifica tudo na hora (RN-013) |
| Concorrência | `cards.version` + `SELECT … FOR UPDATE` | RN-011; também invalida notas após suspensão ou desfazer |
| Desfazer | `review_logs.state_before` restaurado; vale só para o último log do cartão e com `version == card_version_after` | RF-009 |
| Rota da lista | `/terms` (antes `/`); "Revisar" em `/`; sessão em `/review` | Decisão do usuário; combina com `/terms/:id` |
| Frases próprias no rodízio | **Não entram** (fecha a questão em aberto do FRD) | Decisão do usuário; o verso sempre pode destacar um sentido |
| Contagem de cartão novo | As notas seguintes de um cartão apresentado novo hoje contam **só** no limite de novos | Decisão do usuário (como no Anki) |
| Reprocessamento do backlog (RF-019) | Comando único `reenrich-legacy` (com `--dry-run`), rodado na VPS após o deploy; idempotente | Decisão do usuário: confiável (repetível), gasto sob controle, sem dado de negócio em migração |
| Cartões em passo de minutos | Sem teto: contam no limite de revisões, mas não ficam bloqueados por ele | Já estão em andamento |
| Backlog de cartões (RF-002) | Todo termo com enriquecimento e status ≠ `unrecognized` (inclui `failed`/`pending` que já foram `ready`) | Esses termos já chegaram a `ready`; sem isso, só ganhariam cartão no próximo processamento |
| "Ficou ready nos últimos 7 dias" (RN-008) | `cards.term_ready_at`; no backfill, o primeiro `provider_call_logs` com `processing_outcome = 'ready'` do termo (ou `terms.created_at`) | Sem isso, todo o backlog contaria como recente na primeira semana |
| Próxima revisão de cartão novo | "Ainda não revisado" no detalhe (`due_in_days = null`) | O FRD não definia o caso |
| Prompt | `enrich_term.v2`; o arquivo v1 é removido (a versão de cada termo fica em `term_enrichments.prompt_version`; o texto antigo fica no git) | — |
| Scheduler nos testes | Adapter real (determinístico com a semente), sem fake | Fakes são para provedores externos; a lib é pura |
| ADR | `0016-review-scheduling-and-session.md` | Decisão arquitetural nova |

### 1.3 Fatos verificados sobre a lib `fsrs` 6.3.4 (código lido em 2026-12-05)

- `Card(card_id, state, step, stability, difficulty, due, last_review)`; `State`: `Learning=1`, `Review=2`, `Relearning=3`; `Rating`: `Again=1`, `Hard=2`, `Good=3`, `Easy=4`.
- `Scheduler(parameters=DEFAULT_PARAMETERS, desired_retention=0.9, learning_steps=(1 min, 10 min), relearning_steps=(10 min,), maximum_interval=36500, enable_fuzzing=True)`.
- `review_card(card, rating, review_datetime, review_duration) -> (Card, ReviewLog)`: copia o cartão; exige `review_datetime` com offset UTC zero; não conta lapsos nem reps.
- Aprendizado: Again → passo 0 (1 min); Hard no passo 0 → média dos dois primeiros passos (5,5 min); Good → próximo passo ou, no último, `Review` com intervalo em dias; Easy → `Review`. Revisão: Again → `Relearning` passo 0 (10 min); Hard/Good/Easy → dias. Reaprendizado: Good/Easy no último passo → `Review`.
- Intervalo em dias: `round(stability / FACTOR × (retention^(1/DECAY) − 1))`, mínimo 1, máximo `maximum_interval`. `due = review_datetime + intervalo` (horário exato).
- Fuzz (`_get_fuzzed_interval`): só no estado `Review` e com intervalo ≥ 3 dias (`< 2.5` não aplica); faixa `[round(ivl − delta), round(ivl + delta)]` com `delta = 1 + Σ factor × max(min(ivl, end) − start, 0)` sobre `FUZZ_RANGES`, mínimo 2, máximo `maximum_interval`; sorteio `floor(random() × (max − min + 1)) + min`.
- `days_since_last_review` usa `timedelta.days` (períodos de 24 h).
- Sem prévia de intervalos: a prévia é feita chamando `review_card` com cada nota.
- Dependências em runtime: só `typing_extensions`; `torch` só no otimizador opcional (não usado).

### 1.4 Arquitetura relevante (estado após a E2)

- **Backend em camadas**: `domain/` puro (`domain/terms.py`: `TermStatus` = `pending|enriching|ready|failed|unrecognized`, normalização; `domain/enrichment.py`: schema Pydantic da resposta da IA `EnrichmentResult`, `validate_result`, `trigger_effect`, `day_start_utc(now)` com `ZoneInfo("America/Sao_Paulo")`, enums `Frequency` e `CefrLevel`); `application/` com casos de uso usando `AsyncSession` direto; `ports/` (`Clock`, `LLMProvider`, `PasswordHasher`); `adapters/` (`db/models/`, `llm/gemini.py`, `security/`, `clock.py`); `api/v1/` com erros estruturados em `api/v1/errors.py` (`ErrorResponse{detail{code, field, max, ...}}`, mapa `_SIMPLE_ERRORS`); composition root em `core/container.py` (`get_clock`, `get_llm_provider`, ...).
- **Modelos existentes**: `terms` (texto, `status`, fila: `queued_at`, `processing_id`, `reprocess_requested`, `merge_target_id`, ...); `occurrences` (`original_text`, `context_sentence`, `captured_at`, `sense_index` 0-based em `payload.senses`); `term_enrichments` (1:1, `payload` JSONB com `senses[{part_of_speech, definition_en, translation_pt, is_common}]`, `canonical_form`, `ipa_us`, `inflections`, `frequency`, `cefr_level`, ...; `prompt_version`, `edited_by_user`); `example_sentences` (`text`, `translation_pt`, `origin` = `ai_generated|user_written`, `position` das frases da IA); `user_settings` (1:1: `cefr_level`, `interests`, `daily_cost_limit_usd`); `provider_call_logs` (custo por chamada, `processing_outcome` = `ready|unrecognized|failed`).
- **Processamento (E2)**: o worker (`python -m app.workers`) reserva um termo `pending` com `SKIP LOCKED` (`claim_next`), chama o LLM sem transação aberta (`run_processing`) e aplica o resultado em `apply_result` se o `processing_id` ainda bater: `_apply_text` (lema/fusão), `_upsert_enrichment`, `_replace_ai_sentences` (troca todas as frases da IA), `_assign_senses` (sentido das ocorrências). `unrecognized` apaga o enriquecimento. Gatilhos via `request_processing(db, term, reason, now)` (`application/enrichment/triggers.py`). Limite diário de custo em `application/enrichment/budget.py` (`budget_status`, `avg_cost_per_term`).
- **Fusão (E2)**: `merge_terms` move ocorrências e frases próprias do absorvido para o alvo e exclui o absorvido (cascatas do banco).
- **Migrações** até `0003_enrichment`. Testes: `tests/unit/` (sem banco), `tests/integration/` (Postgres via testcontainers), `tests/api/` (fixtures `client`, `auth_client`, `user`, `other_user`, `fake_clock`, `db_session`); fakes em `tests/fakes/` (`FakeClock`, `FakeLLMProvider` com `enrichment_response(...)`); factories em `tests/factories.py` (`make_term`, `make_enrichment`, `make_call_log`, `set_daily_limit`).
- **CLI**: `python -m app.cli <comando>` (`create-user`, `seed-dev`), em `app/cli/__main__.py` com `argparse`.
- **Frontend**: rotas finas em `routes/_authenticated/` (`index.tsx` = lista de termos com search params `q`, `sort`, `status`; `terms/$termId.tsx`; `capture.tsx`; `import.tsx`; `settings.tsx`), telas em `features/{terms,enrichment,settings}/`, `$api` (openapi-react-query) em `src/api/client.ts`, `AppShell` com navegação (links para `/`, `/import`, `/settings`, `/capture`), MSW em `src/test/`.
- **Produção**: `deploy/compose.prod.yaml` (`db`, `migrate`, `api`, `worker`, `web`); `deploy.sh` roda `migrate` antes da `api` e espera o `worker` ficar `healthy`. Sem variáveis de ambiente novas nesta entrega.

### 1.5 Stack e convenções

| Item | Valor |
|---|---|
| Backend | Python 3.14, uv, FastAPI, Pydantic v2, SQLAlchemy 2.0 async, psycopg 3, Alembic, structlog, `fsrs` 6.3.x |
| Frontend | Node 26, pnpm, React, TS strict, Vite, TanStack Router/Query, openapi-fetch + openapi-react-query, Tailwind v4, shadcn/ui |
| Banco | PostgreSQL 18 |
| Testes backend | `unit` (sem banco), `integration` (Postgres via testcontainers), `api` (app via `httpx.AsyncClient`) |
| Testes frontend | Vitest + Testing Library + MSW (`openapi-msw`) |
| Comandos | `just lint`, `just typecheck`, `just test`, `just gen-client`, `just migrate`, `just migration "<msg>"`, `just dev` |

Convenções: código, nomes, endpoints e commits em inglês; documentação e interface em pt-BR; JSON em `snake_case`; tabelas no plural; regras em `domain/`/`application/`, nunca nos routers; provedores externos só via port, com fake; lógica de tempo via `Clock` (`FakeClock` nos testes); validação de negócio no domínio produz um código de erro que o frontend traduz; comentários só para o *porquê*; arquivos gerados (`schema.d.ts`, `routeTree.gen.ts`) não são editados à mão; nenhuma API paga em testes automatizados; `just gen-client` após mudar rotas ou schemas. Commits em Conventional Commits, com aprovação do usuário antes de cada um.

### 1.6 Requisitos do FRD (resumo)

**Conceitos.** *Cartão*: unidade de revisão (um por termo, de significado). *Nota*: Again (não lembrei), Hard (com esforço), Good (lembrei), Easy (na hora). *Estabilidade* (dias): tempo até a chance de lembrar cair a 90%. *Dificuldade* (1–10). *Retenção desejada*: chance de lembrar quando o cartão volta (padrão 0,90). *Passos de aprendizado*: 1 min e 10 min; reaprendizado: 10 min. *Fase*: aprendizado, revisão, reaprendizado. *Lapso*: Again num cartão em revisão. *Fuzz*: variação aleatória pequena do intervalo. *Dia*: começa à meia-noite de Brasília.

**Requisitos funcionais.**

| ID | Resumo |
|---|---|
| RF-001 | Termo que fica `ready` pela 1ª vez ganha cartão `new`; termos que nunca chegaram a `ready` não têm cartão |
| RF-002 | Na entrada da E3, todo termo `ready` ganha cartão `new`; entrada nas sessões controlada por RN-007 e RN-008 |
| RF-003 | Suspender (menu discreto no cartão durante a revisão, tirando-o da sessão; ou no detalhe) e reativar (no detalhe). Suspenso: fora das sessões, progresso congelado; ao reativar, se já venceu, aparece vencido |
| RF-004 | "Revisar" é a tela inicial e item da navegação com contagem ("Revisar · 23"). Com cartões: "23 para hoje · 8 novos", "+12 além do limite" (se houver), botão "Começar". Sem cartões: "Tudo em dia. Amanhã: ~N cartões." |
| RF-005 | Frente: termo em destaque e uma frase (RN-001) com a forma do termo marcada; sem IPA, definição nem tradução; abaixo, texto de ajuda das notas (RN-016) |
| RF-006 | Toque na frente (ou espaço) revela o verso sem espera. Verso, de cima para baixo: (1) sentido da frase em destaque (definição em inglês + tradução); (2) IPA; (3) tradução da frase, se for frase da IA; (4) "Outros sentidos de *termo*", abertos, com definição, tradução e, quando houver, uma frase da IA ligada a cada sentido; (5) aviso de `leech` (RF-015); (6) link para o detalhe |
| RF-007 | Com o verso aberto, quatro botões fixos embaixo (Again, Hard, Good, Easy), cada um com o intervalo resultante (ex.: `Good · 4 d`, formato RN-017), calculado pelo sistema; teclas 1–4 no desktop; sem gestos |
| RF-008 | Cada nota é gravada na hora (agendamento, lapsos, histórico); o próximo cartão aparece sem carregamento; fechar o app não perde nada, e voltar continua de onde parou |
| RF-009 | "Desfazer" só para a última nota, enquanto a tela da sessão estiver aberta: devolve o cartão ao estado anterior (agendamento, lapsos, domínio), apaga o registro do histórico, desconta dos contadores do dia e mostra o cartão de novo pela frente. Recarregar ou sair encerra o desfazer |
| RF-010 | Sem cartões disponíveis: resumo "Sessão concluída" com revisões e novos feitos hoje, previsão de amanhã e, se houver vencidas acima do limite, "Continuar revisando (N restantes)" |
| RF-011 | "Continuar revisando" ignora o limite de revisões do dia; não traz novos além do limite |
| RF-012 | Previsão: "Amanhã: ~N revisões + até M novos". N = cartões vencidos até amanhã e não revisados, no estado atual; M = limite de novos ou menos, se houver menos novos |
| RF-013 | Lista: rótulo (Novo, Aprendendo, Em revisão, Dominado, Problemático, Suspenso) + barras de força, ao lado dos selos da E2 (Processando, Falhou, Não reconhecido, Fusão pendente); termos sem cartão sem rótulo nem barras |
| RF-014 | Filtro "Domínio": Todos, Novo, Aprendendo, Em revisão, Dominado, Problemático, Suspenso, Sem cartão; combina com status, busca e ordenação; suspenso só em "Suspenso" |
| RF-015 | Verso de cartão `leech`: "Você esqueceu este termo N vezes. Que tal rever a definição, adicionar contexto ou suspender?", com link para o detalhe e botão Suspender; nunca suspende sozinho |
| RF-016 | Detalhe de termo com cartão: rótulo e barras; próxima revisão ("em 4 dias", "hoje", "atrasado há 3 dias") ou "Suspenso"; lapsos; Suspender/Reativar |
| RF-017 | Configurações ganham a seção "Revisão" (§2.7) |
| RF-018 | Todo enriquecimento indica o sentido de cada frase de exemplo da IA; sentido inexistente invalida a resposta (chamada de correção da E2). Frases próprias não têm sentido |
| RF-019 | Termos `ready` sem edições manuais cujo enriquecimento não liga frases a sentidos são reprocessados uma vez, no fim da fila, com todas as regras da E2 (limite de custo, lema, fusão, troca das frases da IA). Cartões seguem revisáveis. Termos editados não entram |
| RF-020 | O nome do app não aparece cortado no cabeçalho em 360 px |

**Regras de negócio.**

| ID | Resumo |
|---|---|
| RN-001 | Frase da frente em rodízio: frases de contexto das ocorrências (ordem de captura); sem nenhuma, frases da IA (ordem delas); sem nenhuma, só o termo. Avança a cada nota (desfazer volta), recomeça ao fim; frases novas/excluídas valem a partir da próxima revisão. Marcação: forma original da ocorrência; para frases da IA, o termo ou formas flexionadas; sem achar, sem marcação. **Frases próprias não entram** |
| RN-002 | Verso destaca o sentido da frase (da ocorrência ou da frase da IA). Sem sentido associado (frase da IA não reprocessada, ocorrência capturada depois do último processamento) ou frente só com o termo: todos os sentidos abertos, ordem de frequência, sem destaque. Frase da IA sem sentido: dica "Reprocesse o termo para ligar as frases aos sentidos." |
| RN-003 | O cartão sempre exibe o conteúdo vigente do termo; não guarda cópia |
| RN-004 | FSRS com a retenção das configurações, passos 1 min/10 min, reaprendizado 10 min, fuzz ligado, parâmetros padrão (sem otimização) |
| RN-005 | Disponível: cartão não suspenso, termo `ready` ou reprocessando/`failed` com enriquecimento vigente; intervalo em dias: data de vencimento (Brasília) ≤ hoje (desde a meia-noite); passo de minutos: horário vencido, ou até 20 min no futuro se não houver outro cartão (antecipação); novo: se couber no limite de novos. `unrecognized` fora das sessões, com progresso preservado |
| RN-006 | Ordem: (1) passos de minutos vencidos, do mais antigo; (2) revisões vencidas, por atraso relativo ao intervalo, maior primeiro; (3) novos intercalados uniformemente entre as revisões; (4) passos antecipados |
| RN-007 | Novos por dia: cartões novos com a 1ª nota no dia. Revisões por dia: cartões distintos já fora de `new` com nota no dia; repetições de passos de um cartão já contado não contam de novo; a 1ª nota de um novo conta só nos novos (**e as seguintes no mesmo dia também**, decisão do usuário). Desfazer desconta. "Continuar revisando" conta |
| RN-008 | Ordem dos novos: termos `ready` pela 1ª vez nos últimos 7 dias, do mais recente; depois frequência (`very_common` → `rare`), CEFR (A1 → C2), mais antigo primeiro |
| RN-009 | Novos só entram se as revisões vencidas não feitas couberem no saldo do limite de revisões do dia |
| RN-010 | Contadores e vencimento por data recomeçam à meia-noite de Brasília; sessão que atravessa a meia-noite conta no novo dia |
| RN-011 | Nota só é aceita se o cartão não mudou desde a apresentação; senão, recusada e sessão recarregada |
| RN-012 | Lapsos +1 a cada Again em fase de revisão; nunca diminuem, exceto por desfazer |
| RN-013 | Domínio (primeira regra que vale): `new` (nunca recebeu nota) → `mastered` (estabilidade ≥ limiar, padrão 60 d, e não em reaprendizado) → `leech` (lapsos ≥ limiar, padrão 5) → `learning` (aprendizado/reaprendizado) → `review`. Suspender não altera o domínio (a interface mostra "Suspenso"). Mudar limiar reclassifica tudo na hora |
| RN-014 | Barras (5 posições) pela estabilidade, com L = limiar de dominado: 0 = `new` (cinza); 1: < L/60 (vermelho); 2: L/60 a 7L/60 (laranja); 3: 7L/60 a 21L/60 (amarelo); 4: 21L/60 a L (verde-claro); 5: ≥ L (verde). Sempre com o rótulo de texto |
| RN-015 | Retenção: vale para agendamentos futuros (vencimentos mantidos). Limites: valem na próxima montagem da sessão. Limiares: reclassificam na hora |
| RN-016 | Ajuda: Again "Não lembrei ou lembrei o sentido errado."; Hard "Lembrei com esforço ou só em parte."; Good "Lembrei."; Easy "Lembrei na hora, sem esforço." |
| RN-017 | Intervalos: < 1 h "N min"; < 1 dia "N h"; < 31 dias "N d"; < 12 meses "N m"; ≥ 12 meses "N a", uma casa decimal quando necessário ("1,5 a") |
| RN-018 | Ciclo de vida: 1º `ready` cria; reprocessamento, ocorrência nova, edição, lema mantêm o progresso; `failed` segue revisável; `unrecognized` fica fora até voltar a `ready`; fusão mantém o cartão do sobrevivente e exclui o do absorvido com o histórico; exclusão do termo exclui cartão e histórico |
| RN-019 | Cartões, histórico e configurações pertencem ao usuário; cartão de outro usuário = inexistente |

**Critérios de aceite** (validados em produção na T-018): (1) todo `ready` tem cartão, backlog a 10 novos/dia, recentes primeiro; (2) frente com frase marcada e rodízio, verso com o sentido da frase, IPA e outros sentidos; (3) botões com intervalo, nota sem espera, desfazer; (4) novo+Good volta em 10 min, revisão+Again conta lapso e volta em 10 min; (5) vencidos primeiro, novos intercalados, limites, avalanche, "Continuar revisando"; (6) sem esperas perceptíveis, nota < 300 ms no servidor; (7) previsão de amanhã bate com o dia seguinte, 3 dias seguidos, conferindo latência nos logs; (8) lista com rótulo, barras e filtro, detalhe com bloco "Revisão" e suspensão; (9) 5 lapsos → Problemático com aviso; estabilidade > 60 d → Dominado; (10) configurações com os efeitos da RN-015; (11) frases da IA ligadas a sentidos, backlog reprocessado dentro do limite; (12) "Revisar" é a tela inicial, cabeçalho inteiro em 360 px.

## 2. Modelos de Dados (migração `0004_review`)

### 2.1 `cards` (novo)

| Coluna | Tipo | Nulo | Padrão | Notas | Origem |
|---|---|---|---|---|---|
| `id` | uuid | não | `uuid7()` (app) | PK | — |
| `user_id` | uuid FK `users.id` `ON DELETE CASCADE` | não | — | Isolamento e consultas da sessão | RN-019 |
| `term_id` | uuid FK `terms.id` `ON DELETE CASCADE` | não | — | `UNIQUE(term_id, skill)`; excluir ou fundir o termo apaga o cartão e os logs | RF-001, RN-018 |
| `skill` | varchar(16) | não | `'meaning'` | `CHECK IN ('meaning')`; prepara pronúncia (F-09) | RF-001 |
| `phase` | varchar(16) | não | `'learning'` | `CHECK IN ('learning','review','relearning')` | RN-004 |
| `step` | smallint | sim | `0` | Passo atual (nulo em `review`) | RN-004 |
| `stability` | double precision | sim | — | Nulo enquanto novo | RN-004, RN-013, RN-014 |
| `difficulty` | double precision | sim | — | Nulo enquanto novo | RN-004 |
| `due_at` | timestamptz | não | — | Vencimento (UTC) | RN-005 |
| `last_review_at` | timestamptz | sim | — | — | RN-004 |
| `reps` | integer | não | `0` | `CHECK >= 0`; **`reps = 0` ⇔ novo** | RN-013 |
| `lapses` | integer | não | `0` | `CHECK >= 0`; contado pelo app | RN-012 |
| `front_cursor` | integer | não | `0` | `CHECK >= 0`; posição do rodízio | RN-001 |
| `suspended` | boolean | não | `false` | — | RF-003 |
| `term_ready_at` | timestamptz | não | — | 1º `ready` do termo | RN-008 |
| `version` | integer | não | `1` | +1 a cada nota, desfazer, suspender/reativar | RN-011 |
| `created_at`, `updated_at` | timestamptz | não | `now()` | `TimestampMixin` | — |

Índice: `ix_cards_user_id_due_at (user_id, due_at) WHERE NOT suspended`.

### 2.2 `review_logs` (novo)

| Coluna | Tipo | Nulo | Notas | Origem |
|---|---|---|---|---|
| `id` | uuid (v7) | não | PK; ordenável por tempo | §5.3 FRD |
| `user_id` | uuid FK `users.id` CASCADE | não | Contadores do dia sem join | RN-007 |
| `card_id` | uuid FK `cards.id` CASCADE | não | — | RN-018 |
| `rating` | varchar(8) | não | `CHECK IN ('again','hard','good','easy')` | §5.2 |
| `rating_source` | varchar(8) | não | `CHECK IN ('user','auto')`; sempre `user` | §5.3 |
| `exercise_type` | varchar(24) | não | `CHECK IN ('recognition')`; sempre `recognition` | §5.3 |
| `front_kind` | varchar(16) | sim | `CHECK IN ('occurrence','ai_sentence')`; nulo = só o termo | §5.3 |
| `front_ref_id` | uuid | sim | **Sem FK**: as frases da IA são trocadas a cada reprocessamento | §5.3 |
| `duration_ms` | integer | não | `CHECK >= 0` | §5.2 |
| `was_new` | boolean | não | 1ª nota do cartão (`state_before.reps = 0`) | RN-007 |
| `reviewed_at` | timestamptz | não | UTC, do `Clock` | §5.3 |
| `state_before`, `state_after` | JSONB | não | Snapshot `{phase, step, stability, difficulty, due_at, last_review_at, reps, lapses, front_cursor}` (datas ISO 8601 UTC) | RF-009, §5.3 |
| `card_version_after` | integer | não | Versão do cartão logo após a nota | RF-009 |

Índices: `(user_id, reviewed_at)` e `(card_id, reviewed_at)`.

### 2.3 `user_settings` (colunas novas)

| Coluna | Tipo | Padrão (servidor) | `CHECK` |
|---|---|---|---|
| `desired_retention` | numeric(3,2) | `0.90` | `BETWEEN 0.80 AND 0.97` |
| `new_cards_per_day` | smallint | `10` | `BETWEEN 0 AND 50` |
| `reviews_per_day` | smallint | `100` | `BETWEEN 10 AND 500` |
| `mastered_stability_days` | smallint | `60` | `BETWEEN 14 AND 365` |
| `leech_lapses` | smallint | `5` | `BETWEEN 2 AND 20` |

Sem linha em `user_settings`, a leitura devolve os padrões (como na E2).

### 2.4 `example_sentences.sense_index` (coluna nova)

`smallint NULL`, `CHECK (sense_index >= 0)`, 0-based em `payload.senses` (igual a `occurrences.sense_index`). Preenchida só nas frases da IA geradas com o prompt v2 (RF-018). Frases próprias e frases v1: nulo.

### 2.5 Schema da resposta da IA (mudança em `domain/enrichment.py`)

```python
class GeneratedSentence(_Strict):
    text: str = Field(min_length=1, max_length=SENTENCE_MAX)
    translation_pt: str = Field(min_length=1, max_length=SENTENCE_TRANSLATION_MAX)
    sense: int = Field(ge=1, description="1-based index in senses")
```

Validação cruzada (`_cross_check`): para cada frase, `sense ≤ len(senses)`; senão, `example_sentences.{i}: references sense {n}, which does not exist` (mensagem em inglês para a chamada de correção, RN-008 da E2). O payload gravado em `term_enrichments` não muda (as frases ficam em `example_sentences`).

### 2.6 Migração `0004_review.py` (revisada à mão; `revision="0004"`, `down_revision="0003"`)

1. Cria `cards` e `review_logs` com `CHECK`s e índices; adiciona as colunas de `user_settings` (com `server_default`, preenchendo linhas existentes) e `example_sentences.sense_index`.
2. Backfill dos cartões (RF-002):
   ```sql
   INSERT INTO cards (id, user_id, term_id, skill, phase, step, due_at, reps, lapses,
                      front_cursor, suspended, term_ready_at, version, created_at, updated_at)
   SELECT gen_random_uuid(), t.user_id, t.id, 'meaning', 'learning', 0, now(), 0, 0, 0, false,
          COALESCE((SELECT min(l.created_at) FROM provider_call_logs l
                    WHERE l.term_id = t.id AND l.processing_outcome = 'ready'), t.created_at),
          1, now(), now()
   FROM terms t
   WHERE t.status <> 'unrecognized'
     AND EXISTS (SELECT 1 FROM term_enrichments e WHERE e.term_id = t.id);
   ```
   (`gen_random_uuid()` gera v4 no backfill; ids novos pela aplicação são v7. Não há ordenação por `cards.id`.)
3. `downgrade`: remove colunas e tabelas.

### 2.7 Validações de entrada e mensagens

**Configurações de revisão** (`validate_review_settings`, códigos traduzidos pelo frontend):

| Campo | Regra | Código | Mensagem (pt-BR) | Explicação curta no formulário |
|---|---|---|---|---|
| `desired_retention` | 0,80 a 0,97, até 2 casas | `invalid_retention` | "Informe uma retenção entre 0,80 e 0,97." | "Chance de lembrar quando o cartão volta. Mais alta = mais revisões por dia." |
| `new_cards_per_day` | inteiro 0 a 50 | `invalid_new_per_day` | "Informe de 0 a 50 novos por dia." | "Quantos termos novos entram na revisão por dia." |
| `reviews_per_day` | inteiro 10 a 500 | `invalid_reviews_per_day` | "Informe de 10 a 500 revisões por dia." | "Máximo de revisões por dia; o excedente fica para \"Continuar revisando\"." |
| `mastered_stability_days` | inteiro 14 a 365 | `invalid_mastered_threshold` | "Informe de 14 a 365 dias." | "Força da memória (em dias) a partir da qual o termo conta como dominado." |
| `leech_lapses` | inteiro 2 a 20 | `invalid_leech_threshold` | "Informe de 2 a 20 lapsos." | "Esquecimentos a partir dos quais o termo é marcado como problemático." |

**Nota** (`GradeRequest`): `rating` ∈ enum (422 padrão do FastAPI); `duration_ms` inteiro ≥ 0 (`Field(ge=0)`, 422); `version` inteiro ≥ 1; `extend` booleano (padrão `false`).

**Mensagens da revisão (frontend):**

| Situação | Texto |
|---|---|
| Sem nenhum cartão | "Nenhum cartão ainda. Os termos viram cartões quando o enriquecimento termina." (+ atalho para a captura) |
| Tudo em dia | "Tudo em dia. Amanhã: ~*N* cartões." (*N* = `tomorrow_reviews + tomorrow_new`) |
| Com cartões | "*T* para hoje · *M* novos"; "+*B* além do limite" (se *B* > 0); botão "Começar" |
| Resumo | "Sessão concluída"; "*R* revisões e *M* novos hoje"; "Amanhã: ~*N* revisões + até *M* novos"; botão "Continuar revisando (*B* restantes)" se *B* > 0 |
| `card_stale` | "Este cartão já foi revisado em outra tela. Atualizando…" |
| `card_not_found` | "Este termo foi excluído." |
| Falha de rede/5xx na nota | "Não foi possível salvar a nota. Tente novamente." |
| Aviso `leech` | "Você esqueceu este termo *N* vezes. Que tal rever a definição, adicionar contexto ou suspender?" |
| Dica de reprocessar | "Reprocesse o termo para ligar as frases aos sentidos." |
| Fusão com cartão | "O progresso de revisão de *X* será descartado." |
| Próxima revisão (detalhe) | "hoje" (0), "em *N* dias"/"amanhã" (*N* > 0), "atrasado há *N* dias" (*N* < 0), "Ainda não revisado" (nulo), "Suspenso" |

## 3. Componentes e Módulos

### 3.1 Backend — novos

| Módulo | Responsabilidade | Requisitos |
|---|---|---|
| `app/domain/review.py` | Enums `Rating`, `Phase`, `Mastery` (`new`, `learning`, `review`, `mastered`, `leech`), `FrontKind`, `ExerciseType`, `RatingSource`; `SchedulingState`, `CardState` + snapshot; `apply_grade`; `mastery()`, `strength()`; `ReviewSettings`, `validate_review_settings()`, `ReviewInputError`; `business_date()`; `CardCandidate`, `DayCounters`, `plan_session()`, `order_new()`, `tomorrow_forecast()`; `select_front()`, `find_highlight()`, `back_layout()`. **Puro, sem I/O** | RN-001, RN-002, RN-005 a RN-010, RN-012 a RN-014, §2.7 |
| `app/ports/scheduler.py` | `Scheduler` (Protocol): `review(state: SchedulingState, rating: Rating, now: datetime, *, desired_retention: float, seed: str) -> SchedulingState` | RN-004 |
| `app/adapters/scheduling/fsrs_scheduler.py` | `FsrsScheduler`: converte `SchedulingState` ↔ `fsrs.Card` (`card_id=0`), usa `fsrs.Scheduler(desired_retention, learning_steps, relearning_steps, enable_fuzzing=False)` e aplica o fuzz próprio (§6.6) | RN-004, RF-007 |
| `app/application/review/session.py` | `get_session(db, scheduler, now, user_id, extend)`: candidatos + contadores + `plan_session` + montagem do cartão (`build_card_view`) e prévia | RF-004 a RF-006, RF-010 a RF-012 |
| `app/application/review/grade.py` | `grade_card(...)` | RF-008, RN-007, RN-011, RN-012 |
| `app/application/review/undo.py` | `undo_review(...)` | RF-009 |
| `app/application/review/suspend.py` | `set_suspended(...)` | RF-003 |
| `app/application/review/cards.py` | `ensure_card(db, term, now)` (idempotente); `mastery_sql(settings)` (expressão `CASE`); `card_review_view(card, settings, now)` | RF-001, RF-013, RF-014, RF-016 |
| `app/application/review/dto.py`, `errors.py` | DTOs (`ReviewSessionView`, `ReviewCardView`, `CardReviewView`...) e exceções `CardNotFound`, `CardStale`, `ReviewNotFound`, `UndoUnavailable` | — |
| `app/application/enrichment/reenrich_legacy.py` | `find_legacy(db)` e `enqueue_legacy(db, clock)` | RF-019 |
| `app/application/enrichment/prompts/enrich_term_v2.md` | Prompt com o sentido de cada frase (substitui o v1) | RF-018 |
| `app/api/v1/review.py`, `app/api/v1/schemas/review.py` | Rotas e schemas da revisão | §4 |
| `docs/adr/0016-review-scheduling-and-session.md` | ADR | — |

### 3.2 Backend — alterados

| Módulo | Mudança | Requisitos |
|---|---|---|
| `domain/enrichment.py` | `GeneratedSentence.sense` + validação cruzada; `TriggerReason.PROMPT_UPGRADE` | RF-018, RF-019 |
| `application/enrichment/prompt.py` | `PROMPT_VERSION = "enrich_term.v2"`, arquivo v2 | RF-018 |
| `application/enrichment/process.py` | `_replace_ai_sentences` grava `sense_index = sense − 1`; `apply_result` chama `ensure_card` quando o desfecho é `READY` | RF-001, RF-018 |
| `application/enrichment/settings*.py` (ou novo `application/settings/`, se ficar mais claro) | Lê e grava os 5 campos novos; `SettingsView` com os campos | RF-017 |
| `application/terms/list_terms.py`, `get_term.py`, `dto.py` | Bloco `review` por item/detalhe; filtro `mastery` | RF-013, RF-014, RF-016 |
| `adapters/db/models/` | `Card`, `ReviewLog`; colunas em `UserSettings`, `ExampleSentence` | §2 |
| `api/v1/terms.py`, `settings.py`, `errors.py`, `router.py`, schemas | Parâmetro `mastery`, campos novos, códigos de erro novos, roteador da revisão | §4 |
| `core/container.py` | `get_scheduler() -> Scheduler` (`FsrsScheduler`, instância única) | RN-004 |
| `cli/__main__.py` | Subcomando `reenrich-legacy [--dry-run]` | RF-019 |
| `justfile` | Receita `reenrich-legacy *args` | RF-019 |
| `pyproject.toml` / `uv.lock` | `fsrs>=6.3.4,<7` | RN-004 |
| `tests/factories.py` | `make_card(...)`, `make_review_log(...)` | — |
| `tests/fakes/llm.py` | `enrichment_response` inclui `sense` nas frases | RF-018 |

### 3.3 Frontend

| Onde | O quê | Requisitos |
|---|---|---|
| `routes/_authenticated/index.tsx` | Tela "Revisar" (`ReviewHome`) | RF-004 |
| `routes/_authenticated/review.tsx` | Sessão (`ReviewSession`), search param `extend: boolean` | RF-005 a RF-011 |
| `routes/_authenticated/terms/index.tsx` | Lista (movida de `/`), search params `q`, `sort`, `status`, `mastery` | RF-013, RF-014 |
| `features/review/ReviewHome.tsx` | Estados: sem cartões, tudo em dia, com cartões | RF-004, RF-012 |
| `features/review/ReviewSession.tsx` + `useReviewSession.ts` | Máquina de estados `front → back → submitting → (error)`; id da última nota (desfazer); duração desde a frente; troca de cartão pela resposta da nota; recarga em 409/404 | RF-006 a RF-009, RN-011 |
| `features/review/CardFront.tsx` | Termo + frase com o trecho `[start, end)` marcado | RF-005 |
| `features/review/CardBack.tsx` | Verso na ordem do RF-006; dica de reprocessar | RF-006, RN-002 |
| `features/review/GradeButtons.tsx`, `GradeHelp.tsx`, `format-interval.ts` | Botões fixos com intervalo; ajuda; formato RN-017 | RF-007, RN-016, RN-017 |
| `features/review/useReviewHotkeys.ts` | Espaço revela; 1–4 dão nota | RF-006, RF-007 |
| `features/review/CardMenu.tsx`, `LeechNotice.tsx`, `SessionSummary.tsx` | Suspender na sessão; aviso; resumo e "Continuar revisando" | RF-003, RF-010, RF-011, RF-015 |
| `features/review/StrengthBars.tsx`, `MasteryBadge.tsx`, `labels.ts` | Barras (cor + `aria-label`) e rótulos; usados na lista, no detalhe e na sessão | RF-013, RN-014 |
| `features/review/ReviewBlock.tsx` + `useCardMutations.ts` | Bloco "Revisão" no detalhe; suspender/reativar | RF-016, RF-003 |
| `components/layout/AppShell.tsx` | "Revisar · N" (de `summary.total`); links para `/terms`; cabeçalho em 360 px | RF-004, RF-020 |
| `features/terms/TermList.tsx`, `TermListToolbar.tsx`, `search-params.ts` | Rótulo e barras por item; filtro "Domínio" | RF-013, RF-014 |
| `features/terms/TermDetail.tsx` | Insere o `ReviewBlock` | RF-016 |
| `features/enrichment/MergeBanner.tsx` | Aviso de descarte quando o termo absorvido tem cartão | RN-018 |
| `features/settings/SettingsForm.tsx` | Seção "Revisão" | RF-017 |
| `src/test/handlers.ts` | Handler padrão de `GET /review/session` (o AppShell consulta em toda tela) | — |

### 3.4 Infra, configuração e documentação

- Sem serviço, variável de ambiente ou segredo novo. A migração roda no deploy (serviço `migrate`).
- `deploy/README.md`: seção "Reprocessamento do backlog (E3)".
- `docs/project-overview.md` (§9.2, §10.3, §13, §15), `docs/delivery-plan.md`, `docs/adr/README.md`, `AGENTS.md` (tabela de decisões).

## 4. Interfaces

Todas as rotas exigem sessão (401 sem cookie) e `Origin` válido nas mutações (403, como nas entregas anteriores). Cartão de outro usuário é tratado como inexistente (404).

### 4.1 `GET /api/v1/review/session?extend=false`

- **Saída 200** (`ReviewSessionResponse`):
  ```json
  {
    "summary": {
      "total": 31, "reviews": 23, "new": 8, "beyond_limit": 12,
      "done_reviews": 0, "done_new": 0,
      "tomorrow_reviews": 18, "tomorrow_new": 10,
      "has_any_card": true
    },
    "card": {
      "card_id": "uuid", "version": 3,
      "term": {"id": "uuid", "text": "give up", "ipa": "/ɡɪv ʌp/"},
      "front": {"text": "She gave up smoking.", "highlight": [4, 12], "kind": "occurrence"},
      "back": {
        "highlighted_sense": 0,
        "sentence_translation": null,
        "reprocess_hint": false,
        "senses": [
          {"index": 0, "part_of_speech": "phrasal verb", "definition_en": "...",
           "translation_pt": "desistir", "example": {"text": "...", "translation_pt": "..."}}
        ]
      },
      "leech": null,
      "intervals": {"again": 600, "hard": 172800, "good": 345600, "easy": 777600}
    }
  }
  ```
- `card` é `null` quando a sessão acabou ou não há cartões; `front` é `null` quando a frente mostra só o termo; `highlight` é `[start, end)` em índices de caractere do Python (code points); o frontend aplica com `String.slice` e, se o trecho não corresponder a uma das formas (caractere fora do BMP antes do termo, §9), exibe a frase sem marcação; `back.senses` vem com o sentido destacado primeiro e depois a ordem do payload; `leech` é `{"lapses": N}` quando o domínio é `leech`; `intervals` em segundos (`due_at − now`).
- **Comportamento**: §6.1 a §6.5.
- **Erros**: 401.

### 4.2 `POST /api/v1/cards/{card_id}/reviews`

- **Entrada** (`GradeRequest`): `{"rating": "good", "duration_ms": 5400, "version": 3, "extend": false}`.
- **Saída 200** (`GradeResponse`): `{"review_id": "uuid", "session": ReviewSessionResponse}` (sessão recalculada após a nota).
- **Comportamento**: §6.7. Log estruturado `review_graded` (`card_id`, `rating`, `server_ms`).
- **Erros**: 404 `card_not_found` (inexistente, de outro usuário ou termo excluído); 409 `card_stale` (versão diferente ou cartão suspenso); 422 (rating inválido, `duration_ms < 0`).

### 4.3 `POST /api/v1/reviews/{review_id}/undo`

- **Entrada**: `{"extend": false}`.
- **Saída 200**: `ReviewSessionResponse` com `card` = o cartão restaurado (mesmo que outro tivesse prioridade).
- **Comportamento**: §6.8.
- **Erros**: 404 `review_not_found`; 409 `undo_unavailable`.

### 4.4 `PATCH /api/v1/cards/{card_id}`

- **Entrada**: `{"suspended": true}`.
- **Saída 200** (`CardReviewResponse`): o bloco `review` do detalhe (§4.6).
- **Comportamento**: grava `suspended`, `version += 1`. Idempotente (sem versão no pedido). Na sessão, o cliente busca `GET /review/session` em seguida.
- **Erros**: 404 `card_not_found`.

### 4.5 `GET /api/v1/terms?mastery=...` (alterado)

- **Entrada**: novo parâmetro `mastery` ∈ `all` (padrão), `new`, `learning`, `review`, `mastered`, `leech`, `suspended`, `no_card`; combina com `status`, `q`, `sort`.
- **Saída**: cada item ganha `review: {"mastery": "review", "strength": 3, "suspended": false} | null` (`null` sem cartão).
- **Regras do filtro**: `suspended` = cartões suspensos; os demais estados excluem suspensos; `no_card` = termos sem cartão.

### 4.6 `GET /api/v1/terms/{term_id}` (alterado)

- **Saída**: ganha `review: {"card_id", "version", "mastery", "strength", "suspended", "lapses", "due_in_days"} | null`. `due_in_days` = `business_date(due_at) − business_date(now)` (negativo = atrasado); `null` para cartão novo.

### 4.7 `GET`/`PUT /api/v1/settings` (alterado)

- **Entrada/saída**: os campos atuais + `desired_retention` (decimal), `new_cards_per_day`, `reviews_per_day`, `mastered_stability_days`, `leech_lapses` (inteiros). O `PUT` exige todos os campos (o formulário envia tudo).
- **Erros**: 422 com os códigos da §2.7.
- **Comportamento**: não altera cartões (RN-015).

### 4.8 CLI `python -m app.cli reenrich-legacy [--dry-run]` (`just reenrich-legacy`)

- Seleciona termos com `status = 'ready'`, `term_enrichments.prompt_version = 'enrich_term.v1'` e `edited_by_user = false`.
- `--dry-run`: imprime a quantidade e a estimativa (`quantidade × avg_cost_per_term`, ou "sem custo médio ainda"), sem alterar nada.
- Sem a flag: para cada termo, em ordem de `created_at`, trava (`FOR UPDATE`) e chama `request_processing(db, term, TriggerReason.PROMPT_UPGRADE, now)` (efeito `ENQUEUE`: `status = pending`, `queued_at = now`, fim da fila); imprime quantos foram enfileirados. Repetir não reenfileira termos já `pending`/`enriching` nem os já em v2.

### 4.9 Códigos de erro novos (`api/v1/errors.py`)

| Exceção | HTTP | `code` |
|---|---|---|
| `CardNotFound` | 404 | `card_not_found` |
| `CardStale` | 409 | `card_stale` |
| `ReviewNotFound` | 404 | `review_not_found` |
| `UndoUnavailable` | 409 | `undo_unavailable` |
| `ReviewInputError` | 422 | `invalid_retention`, `invalid_new_per_day`, `invalid_reviews_per_day`, `invalid_mastered_threshold`, `invalid_leech_threshold` (com `field`) |

## 5. Gestão de Estado

### 5.1 Fase do cartão (FSRS) e domínio

| Fase atual | Nota | Nova fase | Lapsos | Observação |
|---|---|---|---|---|
| novo (`reps = 0`, `learning`, passo 0) | Again / Hard / Good | `learning` | — | 1 min / 5,5 min / 10 min |
| novo | Easy | `review` | — | Dias |
| `learning` | Again | `learning` passo 0 | — | 1 min |
| `learning` | Good no último passo, ou Easy | `review` | — | Dias |
| `review` | Again | `relearning` passo 0 | +1 | 10 min; estabilidade cai |
| `review` | Hard / Good / Easy | `review` | — | Intervalo crescente |
| `relearning` | Again | `relearning` passo 0 | — | 10 min |
| `relearning` | Good / Easy | `review` | — | Dias |
| qualquer | Desfazer | anterior | anterior | Restaura `state_before` |

O domínio é derivado a cada leitura (§6.4); nunca é gravado.

### 5.2 Suspensão

| Situação | Ação | Resultado |
|---|---|---|
| Ativo | Suspender (sessão ou detalhe) | `suspended = true`, `version += 1`; fora das sessões; agendamento intocado |
| Suspenso | Reativar (detalhe) | `suspended = false`, `version += 1`; se `due_at` já passou, aparece vencido |

### 5.3 Disponibilidade conforme o termo

Candidato à sessão = cartão não suspenso **e** existe `term_enrichments` do termo **e** `terms.status <> 'unrecognized'`. Isso cobre `ready`, `pending`/`enriching`/`failed` com enriquecimento anterior, e exclui `unrecognized` (cujo enriquecimento foi apagado) mantendo o progresso.

### 5.4 Concorrência

- **Nota**: `SELECT … FROM cards JOIN terms … WHERE cards.id = :id AND cards.user_id = :user FOR UPDATE OF cards`; compara `version`. Duas notas simultâneas com a mesma versão: a segunda espera a trava e recebe `card_stale`.
- **Desfazer**: trava o cartão; exige que o log seja o mais recente do cartão (`ORDER BY reviewed_at DESC, id DESC LIMIT 1`) e `cards.version = card_version_after`.
- **Worker**: não altera cartões; só cria (`INSERT … ON CONFLICT DO NOTHING`) dentro da transação de `apply_result`.
- **Fusão/exclusão durante a sessão**: a cascata apaga o cartão; a nota seguinte recebe 404 `card_not_found`.
- **Sessão sem estado no servidor**: cada resposta recalcula a sessão. O cliente guarda só o cartão atual, a fase da tela, o instante em que a frente apareceu e o `review_id` da última nota.

## 6. Lógica de Negócio

### 6.1 Candidatos e contadores (`application/review/session.py`)

Uma consulta traz os candidatos (§5.3) com `cards.*`, `terms.created_at`, `payload->>'frequency'`, `payload->>'cefr_level'`. O conjunto é pequeno (centenas a poucos milhares) e vai inteiro para o domínio.

Contadores do dia (`start = day_start_utc(now)`):

```sql
-- new_done
SELECT count(*) FROM review_logs WHERE user_id = :u AND reviewed_at >= :start AND was_new;
-- reviews_done
SELECT count(DISTINCT card_id) FROM review_logs
WHERE user_id = :u AND reviewed_at >= :start AND NOT was_new
  AND card_id NOT IN (SELECT card_id FROM review_logs
                      WHERE user_id = :u AND reviewed_at >= :start AND was_new);
```

Notas com `extend` contam normalmente (RN-007). Desfazer apaga o log, descontando automaticamente.

### 6.2 Montagem da sessão (`domain/review.py: plan_session`; RN-005 a RN-009, RF-011)

```
entrada: candidatos, counters {new_done, reviews_done}, settings, now, extend
hoje = business_date(now)

minute_due   = [c | c.reps>0, c.phase ∈ {learning, relearning}, c.due_at ≤ now]        ordena (due_at, id)
minute_ahead = [c | idem, now < c.due_at ≤ now + 20 min]                                ordena (due_at, id)
day_due      = [c | c.phase = review, business_date(c.due_at) ≤ hoje]
               ordena por atraso relativo desc: (now − due_at) / (due_at − last_review_at), depois id
new          = order_new([c | c.reps = 0], now)

review_room = ∞ se extend, senão max(0, reviews_per_day − reviews_done)
reviews     = day_due[:review_room]
beyond      = 0 se extend, senão len(day_due) − len(reviews)
new_room    = max(0, new_cards_per_day − new_done)
new_today   = new[:new_room] se len(day_due) ≤ review_room, senão []                  # RN-009

próximo:
  se minute_due: minute_due[0]                                  # sem teto
  senão se reviews ou new_today:
      Nt = new_done + len(new_today); Rt = reviews_done + len(reviews)
      escolhe novo se new_today e (não reviews ou new_done/Nt < reviews_done/Rt)
      senão reviews[0]                                           # RN-006 item 3
  senão se minute_ahead: minute_ahead[0]                         # antecipação
  senão: nenhum

ahead_served = len(minute_ahead) se (não minute_due e não reviews e não new_today) senão 0
summary.total   = len(minute_due) + len(reviews) + len(new_today) + ahead_served       # L3
summary.reviews = len(minute_due) + len(reviews) + ahead_served
summary.new     = len(new_today)
summary.beyond_limit = beyond
summary.done_reviews, done_new = counters
summary.has_any_card = existe algum cartão candidato
```

O intercalamento escolhe o tipo que está "atrasado" na proporção do dia: com 23 revisões e 8 novos, sai um novo a cada 3–4 revisões, e os passos de 10 min vencem durante a sessão. `summary.total` e a sessão concordam: se a home mostra 0, "Começar" não traz nada.

### 6.3 Ordem dos novos e previsão (RN-008, RF-012)

```
order_new(cards, now):
  recentes = [c | c.term_ready_at ≥ now − 7 d] ordena term_ready_at desc
  demais   = resto ordena (rank_frequência, rank_cefr, term_ready_at, id)
             rank_frequência: very_common=0, common=1, uncommon=2, rare=3, ausente=4
             rank_cefr: A1=0 … C2=5, ausente=6
  retorna recentes + demais

tomorrow_forecast(candidatos, settings, now):
  amanhã = business_date(now) + 1
  N = |{c | c.reps > 0, business_date(c.due_at) ≤ amanhã}|
  M = min(new_cards_per_day, |{c | c.reps = 0}|)
```

### 6.4 Domínio e barras (`mastery`, `strength`; RN-013, RN-014)

```
mastery(c, L, P):
  se c.reps = 0: new
  se c.stability ≥ L e c.phase ≠ relearning: mastered
  se c.lapses ≥ P: leech
  se c.phase ∈ {learning, relearning}: learning
  senão: review

strength(c, L):
  se c.reps = 0: 0
  s = c.stability
  s < L/60 → 1 ; s < 7L/60 → 2 ; s < 21L/60 → 3 ; s < L → 4 ; senão → 5
```

`mastery_sql(settings)` replica `mastery` como `CASE` sobre as colunas de `cards` (com `suspended` tratado à parte no filtro). Um teste parametrizado compara as duas em uma tabela de casos.

### 6.5 Frente e verso (`select_front`, `find_highlight`, `back_layout`; RN-001, RN-002)

```
select_front(cursor, ocorrências, frases_ia):
  fontes = [ocorrências com context_sentence, ordem (captured_at, id)]
           → FrontChoice(kind=occurrence, ref=occ.id, text=occ.context_sentence,
                         sense=occ.sense_index, translation=None, forms=[occ.original_text])
  se vazio: [frases da IA, ordem position]
           → FrontChoice(kind=ai_sentence, ref=s.id, text=s.text, sense=s.sense_index,
                         translation=s.translation_pt, forms=[canonical_form, *inflections, term.text])
  se vazio: None
  retorna fontes[cursor mod len(fontes)]

find_highlight(sentence, forms):
  normaliza aspas curvas → retas nos dois lados (sem mudar os comprimentos)
  para cada forma, da mais longa para a mais curta:
     procura sem diferenciar maiúsculas, com limite de palavra (\b...\b, regex escapado)
     achou → (start, end) da 1ª ocorrência
  nenhuma → None

back_layout(senses, choice, frases_ia):
  destaque = choice.sense se choice e choice.sense não nulo e < len(senses), senão None
  ordem = [destaque] + demais índices na ordem do payload   (sem destaque: ordem do payload)
  exemplo de cada sentido = 1ª frase da IA (ordem position) com sense_index = i, exceto a da frente
  reprocess_hint = choice.kind = ai_sentence e choice.sense nulo
  sentence_translation = choice.translation (só frases da IA)
```

Frases próprias (`origin = user_written`) nunca entram no rodízio.

### 6.6 Agendamento e prévia (`FsrsScheduler`; RN-004, RF-007)

```
review(state, rating, now, desired_retention, seed):
  card = fsrs.Card(card_id=0, state=…, step, stability, difficulty, due=state.due_at,
                   last_review=state.last_review_at)
  scheduler = fsrs.Scheduler(desired_retention=desired_retention,
                             learning_steps=(1 min, 10 min), relearning_steps=(10 min,),
                             enable_fuzzing=False)
  novo, _ = scheduler.review_card(card, Rating(rating), review_datetime=now)
  se novo.state = Review:
      dias = (novo.due − now).days
      se dias ≥ 3:
          (min, max) = faixa_fuzz(dias)              # mesma fórmula da lib, FUZZ_RANGES importado
          dias = min(floor(Random(seed).random() × (max − min + 1)) + min, maximum_interval)
          novo.due = now + dias
  retorna SchedulingState(novo)

prévia (session.py): para cada nota r em {again, hard, good, easy}:
  intervals[r] = (review(state, r, now, retention, seed=f"{card.id}:{card.reps}").due_at − now) em segundos
```

A nota grava com a mesma semente; a prévia e o resultado só divergem se o `now` da nota cruzar um limite de 24 h desde a última revisão (raro).

### 6.7 Registrar nota (`grade_card`; RF-008, RN-011, RN-012)

```
card ← cartão do usuário com FOR UPDATE (join termo)          senão CardNotFound
se card.version ≠ req.version ou card.suspended: CardStale
before = snapshot(card)
front  = select_front(card.front_cursor, ...)                   # para o log
sched  = scheduler.review(before.scheduling, rating, now, settings.desired_retention,
                          seed=f"{card.id}:{card.reps}")
after  = apply_grade(before, rating, sched):
           reps + 1; front_cursor + 1
           lapses + 1 se before.phase = review e rating = again
grava card ← after; card.version += 1
insere review_log(rating, 'user', 'recognition', front.kind, front.ref, duration_ms,
                  was_new = before.reps = 0, reviewed_at = now,
                  state_before = before, state_after = after, card_version_after = card.version)
commit
log "review_graded" (server_ms)
retorna (review_id, get_session(..., extend))
```

### 6.8 Desfazer (`undo_review`; RF-009)

```
log ← review_log do usuário                                      senão ReviewNotFound
card ← cartão do log com FOR UPDATE
último ← log mais recente do cartão
se último.id ≠ log.id ou card.version ≠ log.card_version_after: UndoUnavailable
card ← log.state_before (agendamento, reps, lapses, front_cursor); card.version += 1
apaga o log; commit
retorna get_session(..., extend) com card forçado = este cartão
```

### 6.9 Criação do cartão (`ensure_card`; RF-001, RN-018)

Em `apply_result`, quando o desfecho é `READY`, na mesma transação:

```sql
INSERT INTO cards (id, user_id, term_id, skill, phase, step, due_at, term_ready_at, ...)
VALUES (:uuid7, :user, :term, 'meaning', 'learning', 0, :now, :now, ...)
ON CONFLICT (term_id, skill) DO NOTHING;
```

Reprocessamentos, edições, lema e `failed` não tocam no cartão. `unrecognized` não cria e não apaga.

## 7. Tarefas de Implementação

Em todas as tarefas: `just lint`, `just typecheck` e os testes relevantes passam; tarefas que mudam rotas ou schemas terminam com `just gen-client`. Nenhum teste chama o Gemini. Os testes de agendamento usam o `FsrsScheduler` real (determinístico com a semente) e o `FakeClock`.

### 7.1 Sessões de desenvolvimento

A E3 vai num único PR (`feat/F-06-spaced-repetition`). Cada sessão roda numa conversa nova, com a skill `feature-development`, e termina num ponto estável.

| Sessão | Tarefas | Entrega | Leitura inicial |
|---|---|---|---|
| 1 | T-001, T-002, T-003 | Domínio da revisão (estados, sessão, frente/verso); só testes unitários | §1, §2.1–§2.2 (snapshot), §6.2–§6.5, §7 (T-001–T-003); `domain/enrichment.py` (padrões, `day_start_utc`), `domain/terms.py` |
| 2 | T-004, T-005 | Port e adapter FSRS; migração `0004` com backfill | §1.3, §2, §3.1 (port/adapter), §6.6, §7 (T-004, T-005); `migrations/versions/0003_enrichment.py`, `adapters/db/models/`, `core/container.py`, `tests/factories.py` |
| 3 | T-006, T-007 | Prompt v2, cartão criado ao ficar `ready`, comando `reenrich-legacy` | §2.4–§2.5, §4.8, §6.9, §7 (T-006, T-007); `application/enrichment/{process,prompt,triggers,budget}.py`, `prompts/enrich_term_v1.md`, `cli/__main__.py`, `tests/fakes/llm.py` |
| 4 | T-008, T-009 | Configurações de revisão e `GET /review/session` + `gen-client` | §2.3, §2.7, §4.1, §4.7, §5.3, §6.1–§6.6, §7 (T-008, T-009); `application/enrichment/settings*.py`, `api/v1/{settings,errors}.py`, `tests/api/conftest.py` |
| 5 | T-010, T-011 | Nota, desfazer, suspensão, bloco `review` na lista e no detalhe + `gen-client` | §4.2–§4.6, §4.9, §5.4, §6.4, §6.7–§6.8, §7 (T-010, T-011); `application/terms/{list_terms,get_term,ownership,dto}.py`, `application/enrichment/merge.py` |
| 6 | T-012, T-013 | Rotas (`/`, `/terms`, `/review`), navegação, cabeçalho; "Revisar" e sessão básica | §2.7 (mensagens), §3.3, §4.1–§4.2, §7 (T-012, T-013); `routes/`, `AppShell.tsx`, `features/terms/search-params.ts`, `src/test/handlers.ts`, `src/api/client.ts` |
| 7 | T-014, T-015, T-016 | Desfazer, suspender, aviso, resumo; lista e detalhe; configurações | §2.7, §3.3, §4.3–§4.7, §7 (T-014–T-016); `TermList`, `TermListToolbar`, `TermDetail`, `MergeBanner`, `SettingsForm` |
| 8 | T-017 | Documentação, ADR 0016, runbook; abertura do PR | §1.2, §9, §10, §7 (T-017); `docs/`, `AGENTS.md`, `deploy/README.md` |
| — | T-018 | Produção (operacional, com o usuário) | Após o merge |

**Abertura** (trocando número e tarefas):
> Implemente a sessão *N* do blueprint `docs/spaced-repetition/blueprint-spaced-repetition.md` (T-xxx, T-yyy) com a skill feature-development.

**Encerramento de toda sessão:** `just lint`, `just typecheck` e `just test` verdes (`just gen-client` nas sessões 4 e 5); commit apresentado ao usuário e feito só após aprovação; memória `e3-progress` atualizada (sessão concluída, hash do commit, desvios do blueprint).

**Encerramentos específicos:**
- **Sessão 3**: checagem manual do prompt v2 com o Gemini real em 2 termos (chave do `.env` local; centavos), conferindo os sentidos das frases.
- **Sessão 6**: conferência visual em 360 px (DevTools) e uma rodada de revisão no celular pela rede local.
- **Sessão 8**: abertura do PR (sem rodapé de IA) após aprovação do usuário.

### 7.2 Fase A — Domínio (`app/domain/review.py`)

#### T-001 — Estados, nota, domínio, barras e configurações

- **O que**: enums `Rating`, `Phase`, `Mastery`, `FrontKind`, `ExerciseType`, `RatingSource`; `SchedulingState(phase, step, stability, difficulty, due_at, last_review_at)` e `CardState(scheduling, reps, lapses, front_cursor)` com `to_snapshot()`/`from_snapshot()` (formato da §2.2); `apply_grade(before, rating, scheduled) -> CardState` (§6.7); `mastery()` e `strength()` (§6.4); `ReviewSettings` + `validate_review_settings(...)` com `ReviewInputError(code, field)` e os códigos da §2.7; `business_date(now)` (data em `America/Sao_Paulo`, reaproveitando o `ZoneInfo` da E2).
- **Onde**: `backend/app/domain/review.py`, `backend/tests/unit/test_review_domain.py`.
- **Dependências**: —
- **Critério de aceite**: RN-012, RN-013 (ordem das regras; `leech` volta a `mastered` com estabilidade alta e a `leech` após novo lapso), RN-014 com L = 60 e L = 30; faixas da §2.7.
- **Testes**: unitários — lapso em revisão+Again; sem lapso em aprendizado/reaprendizado+Again; reps e cursor +1; snapshot ida e volta (datas UTC); cada linha da tabela da RN-013, inclusive reaprendizado com estabilidade ≥ L (não é `mastered`); fronteiras das barras (0,99/1/6,99/7/20,99/21/59,99/60 com L = 60; proporcionais com L = 30); configurações: 0,79/0,80/0,97/0,98, 0,925 (3 casas) recusado, novos −1/0/50/51, revisões 9/10/500/501, dominado 13/14/365/366, problemático 1/2/20/21; `business_date` às 02:59 e 03:00 UTC.
- **Complexidade**: Média.

#### T-002 — Montagem da sessão e previsão

- **O que**: `CardCandidate` (id, phase, reps, due_at, last_review_at, term_ready_at, frequency, cefr_level), `DayCounters(new_done, reviews_done)`, `SessionPlan(next_card_id, summary)`, `plan_session(...)` (§6.2, incluindo `ahead_served` no `total`), `order_new(...)` e `tomorrow_forecast(...)` (§6.3).
- **Onde**: `backend/app/domain/review.py`, `backend/tests/unit/test_review_session.py`.
- **Dependências**: T-001.
- **Critério de aceite**: RN-005 a RN-010 e RF-011 cobertos com relógio fixo; `summary.total` coerente com o próximo cartão (L3).
- **Testes**: unitários — prioridade (passos vencidos > revisões/novos > antecipados); antecipação a 20 min sim e a 21 min não, e só sem outro cartão; disponível desde a meia-noite de Brasília (02:59 vs 03:00 UTC); atraso relativo (2 d atrasado 2 d antes de 30 d atrasado 3 d); intercalamento 23+8 (nenhum bloco de novos no fim; novos espalhados); limite de revisões com `beyond_limit`; `extend` ignora o limite, zera `beyond_limit` e não traz novos além do limite; avalanche bloqueia novos; limite de novos 0; contadores do dia reduzem saldos; passos de minutos servidos mesmo com o limite de revisões esgotado; ordem dos novos (recentes ≤ 7 d por data desc; depois frequência, CEFR, data; ausentes por último); previsão (N com cartões até amanhã, M limitado pelos novos disponíveis); só antecipados → `total` > 0 e próximo = antecipado (L3); sem candidatos → `has_any_card = false`.
- **Complexidade**: Alta.

#### T-003 — Frente e verso

- **O que**: `FrontChoice`, `select_front(...)`, `find_highlight(...)`, `back_layout(...)` (§6.5).
- **Onde**: `backend/app/domain/review.py`, `backend/tests/unit/test_review_card_content.py`.
- **Dependências**: T-001.
- **Critério de aceite**: RN-001 (frases próprias fora), RN-002 e os edge cases de frase.
- **Testes**: unitários — rodízio dá a volta (cursor 0..n+1); ocorrências sem frase ignoradas; frases da IA só sem ocorrência com frase; frases próprias nunca entram; nenhuma frase → `None`; marcação sem diferenciar maiúsculas; limite de palavra (`up` não marca em `cup`); aspas curvas na frase e na forma; forma flexionada (`gave up`); forma mais longa preferida; "gave it up" para "give up" sem marcação; `sense_index` fora da faixa → sem destaque; destaque primeiro e demais na ordem do payload; exemplo por sentido excluindo a frase da frente; frase da IA sem sentido → `reprocess_hint`; ocorrência sem sentido → sem dica; tradução só para frase da IA.
- **Complexidade**: Média.

### 7.3 Fase B — Agendamento e persistência

#### T-004 — Port `Scheduler` e adapter FSRS

- **O que**: `ports/scheduler.py`; `adapters/scheduling/fsrs_scheduler.py` (§6.6), com conversão de fases (`learning`↔`State.Learning`...) e fuzz próprio; `get_scheduler()` em `core/container.py` (instância única); `fsrs>=6.3.4,<7` no `pyproject.toml` (`uv lock`).
- **Onde**: arquivos citados; `backend/tests/unit/test_fsrs_scheduler.py`.
- **Dependências**: T-001.
- **Critério de aceite**: RN-004 e a tabela da §5.1; mesma semente → mesmo `due_at`.
- **Testes**: unitários — novo: Again 1 min, Hard 5,5 min, Good 10 min, Easy em dias; Good no último passo → `review` em dias; revisão+Again → `relearning` 10 min com estabilidade menor; Hard < Good < Easy em revisão; reaprendizado+Good → `review`; determinismo (mesma semente, mesmo resultado; sementes diferentes variam dentro da faixa); intervalo com fuzz dentro de `faixa_fuzz` (comparada a valores calculados à mão para 3, 10 e 50 dias); intervalos < 3 d sem fuzz; retenção 0,95 < 0,90 em dias; `now` sem UTC recusado.
- **Complexidade**: Média.

#### T-005 — Modelos ORM e migração `0004_review`

- **O que**: modelos `Card` e `ReviewLog` (§2.1–§2.2) exportados em `models/__init__.py`; colunas em `UserSettings` e `ExampleSentence` (§2.3–§2.4); migração gerada por `just migration "review"`, renomeada para `0004_review.py` e revisada à mão (§2.6); factories `make_card(...)` e `make_review_log(...)` em `tests/factories.py` (L4).
- **Onde**: `backend/app/adapters/db/models/{card,review_log,user_settings,example_sentence,__init__}.py`, `backend/migrations/versions/0004_review.py`, `backend/tests/factories.py`, `backend/tests/integration/test_review_schema.py`.
- **Dependências**: T-001.
- **Critério de aceite**: RF-002; cascatas da RN-018; `just migrate` aplica; o teste existente de downgrade até `base` e upgrade até `head` passa.
- **Testes**: integração — `UNIQUE(term_id, skill)`; excluir termo apaga cartão e logs; `CHECK`s (fase, nota, `reps`/`lapses` negativos, faixas das configurações, `sense_index < 0`, `duration_ms < 0`); backfill com dados inseridos entre `0003` e `0004`: `ready` ganha cartão; `failed` e `pending` com enriquecimento ganham; `unrecognized`, `pending` sem enriquecimento e `failed` sem enriquecimento não; `term_ready_at` = 1º log `ready` ou `terms.created_at`; linhas existentes de `user_settings` recebem os padrões.
- **Complexidade**: Média.

### 7.4 Fase C — Enriquecimento (mudança na E2)

#### T-006 — Frase ligada ao sentido e criação do cartão

- **O que**: `GeneratedSentence.sense` + validação cruzada (§2.5); `prompts/enrich_term_v2.md` (v1 removido) com a instrução: cada frase de exemplo traz `"sense"`, o índice 1-based do sentido que usa, variando os sentidos comuns; `PROMPT_VERSION = "enrich_term.v2"`; `_replace_ai_sentences` grava `sense_index = sense − 1`; `ensure_card` em `application/review/cards.py` chamado por `apply_result` quando `READY` (§6.9); `enrichment_response` do `FakeLLMProvider` e fixtures de processamento com `sense` (L4).
- **Onde**: `backend/app/domain/enrichment.py`, `backend/app/application/enrichment/{prompt,process}.py`, `backend/app/application/enrichment/prompts/enrich_term_v2.md`, `backend/app/application/review/cards.py`, `backend/tests/fakes/llm.py`, `backend/tests/unit/{test_enrichment_domain,test_enrichment_prompt}.py`, `backend/tests/integration/test_enrichment_process.py`.
- **Dependências**: T-005.
- **Critério de aceite**: RF-001, RF-018, RN-018 (reprocessar mantém o progresso).
- **Testes**: unitários — `sense` 0 recusado pelo schema; `sense` > número de sentidos recusado com a mensagem específica; schema enviado ao provedor contém `sense`; prompt v2 carregado. Integração — processamento grava `sense_index`; 1º `ready` cria o cartão (`term_ready_at = now`); reprocessar não cria outro nem altera o progresso de um cartão já revisado; `unrecognized` não cria e não apaga cartão existente; resposta com sentido inválido segue para a chamada de correção.
- **Checagem manual**: 2 termos reais processados com o Gemini local; conferir que as frases trazem sentidos coerentes.
- **Complexidade**: Média.

#### T-007 — Comando `reenrich-legacy`

- **O que**: `TriggerReason.PROMPT_UPGRADE` (efeito igual a `MANUAL` para termos `ready` sem edição: `ENQUEUE`); `application/enrichment/reenrich_legacy.py` (§4.8); subcomando na CLI; receita `just reenrich-legacy *args` (roda `uv run python -m app.cli reenrich-legacy {{args}}` em `backend/`).
- **Onde**: arquivos citados; `backend/tests/integration/test_reenrich_legacy.py`.
- **Dependências**: T-006.
- **Critério de aceite**: RF-019; repetível sem reenfileirar.
- **Testes**: integração — seleciona só `ready` + v1 + sem edição (exclui editado, v2, `failed`, `pending`); enfileirados vão para o fim da fila (`queued_at` posterior aos existentes); `--dry-run` não altera nada e informa a quantidade; segunda execução enfileira 0.
- **Complexidade**: Baixa.

### 7.5 Fase D — Casos de uso e API

#### T-008 — Configurações de revisão

- **O que**: leitura (com padrões) e gravação dos 5 campos; `SettingsResponse`/`SettingsUpdateRequest` com os campos (§4.7); handler 422 para `ReviewInputError`.
- **Onde**: `backend/app/application/enrichment/settings.py`, `settings_view.py` (ou mover para `application/settings/`), `backend/app/api/v1/{settings,errors}.py`, `backend/app/api/v1/schemas/settings.py`, `backend/tests/api/test_settings.py`.
- **Dependências**: T-001, T-005.
- **Critério de aceite**: RF-017, §2.7, RN-015 (o PUT não altera cartões).
- **Testes**: API — padrões sem linha em `user_settings`; ida e volta com todos os campos; cada campo fora da faixa → 422 com `code` e `field`; mudar a retenção não altera o `due_at` de cartões existentes.
- **Complexidade**: Baixa.

#### T-009 — Sessão (`GET /review/session`)

- **O que**: `application/review/session.py` (§6.1–§6.6): candidatos, contadores, `plan_session`, `build_card_view` (conteúdo atual pela T-003; prévia pela T-004), `tomorrow_forecast`; DTOs; rota e schemas em `api/v1/review.py` e `schemas/review.py`; registro no `router.py`; `just gen-client`.
- **Onde**: arquivos citados; `backend/tests/api/test_review_session.py`, `backend/tests/integration/test_review_counters.py`.
- **Dependências**: T-002, T-003, T-004, T-005, T-008.
- **Critério de aceite**: RF-004 a RF-006, RF-010 a RF-012, RN-003, RN-005 a RN-010, §5.3.
- **Testes**: integração — `new_done`; `reviews_done` distinto e excluindo os cartões novos de hoje; notas com `extend` contam (L6); virada do dia zera os contadores. API — sem cartões → `has_any_card = false` e `card = null`; tudo em dia → previsão preenchida; cartão com frente, verso e `intervals` (Good de um novo = 600 s); termo `pending`/`failed` com enriquecimento aparece; `unrecognized` e suspenso não aparecem; edição de definição aparece no próximo cartão (RN-003); `extend` traz vencidos além do limite; cartões de `other_user` nunca aparecem (RN-019).
- **Complexidade**: Alta.

#### T-010 — Nota e desfazer

- **O que**: `grade.py` e `undo.py` (§6.7–§6.8); `POST /cards/{id}/reviews` e `POST /reviews/{id}/undo`; erros da §4.9; log `review_graded`; `just gen-client`.
- **Onde**: `backend/app/application/review/{grade,undo,errors}.py`, `backend/app/api/v1/{review,errors}.py`, schemas; `backend/tests/api/test_review_grade.py`, `backend/tests/integration/test_review_concurrency.py`.
- **Dependências**: T-009.
- **Critério de aceite**: RF-008, RF-009, RN-007, RN-011, RN-012; critérios 3 e 4.
- **Testes**: API — novo+Good → `due_at = now + 10 min`, some da sessão e reaparece após avançar o `FakeClock` 10 min; revisão+Again → lapso +1, 10 min; log com antes/depois, frente, duração, `was_new`, `card_version_after`; versão antiga → 409 `card_stale`; cartão suspenso → 409; termo excluído → 404; cartão de `other_user` → 404 na nota, no desfazer (log de outro usuário) (L1); `duration_ms = -1` → 422 (L2); rating inválido → 422; desfazer restaura agendamento, lapsos, reps e cursor, apaga o log, desconta o contador e devolve o mesmo cartão; desfazer nota que não é a última do cartão → 409; desfazer após suspender → 409. Integração — duas notas simultâneas com a mesma versão → uma aceita, outra `card_stale` (sessões com commit real, como `test_terms_concurrency.py`).
- **Complexidade**: Alta.

#### T-011 — Suspender, detalhe e lista

- **O que**: `suspend.py` e `PATCH /cards/{id}` (§4.4); `card_review_view` e bloco `review` em `GET /terms/{id}` (§4.6); `mastery_sql` e bloco `review` + filtro `mastery` em `GET /terms` (§4.5); `just gen-client`.
- **Onde**: `backend/app/application/review/{suspend,cards}.py`, `backend/app/application/terms/{list_terms,get_term,dto}.py`, `backend/app/api/v1/{terms,review}.py`, schemas; `backend/tests/api/{test_review_cards,test_terms_list,test_terms_detail,test_enrichment_merge}.py`, `backend/tests/integration/test_review_mastery_sql.py`.
- **Dependências**: T-001, T-005, T-010 (sessão).
- **Critério de aceite**: RF-003, RF-013, RF-014, RF-016, RN-013 (limiar alterado reclassifica).
- **Testes**: API — suspender/reativar (vencido continua vencido; `version` +1); `due_in_days` hoje/futuro/atrasado/novo; cada valor do filtro (inclusive `suspended` exclusivo e `no_card`) combinado com `status` e busca; mudar o limiar de dominado muda o filtro e as barras; `PATCH` em cartão de `other_user` → 404 e a lista não mistura usuários (L1); fusão mantém o cartão do alvo com o progresso e apaga o do absorvido com os logs (L7). Integração — `mastery_sql` e `mastery()` concordam numa tabela de casos.
- **Complexidade**: Média.

### 7.6 Fase E — Frontend

#### T-012 — Rotas, navegação e cabeçalho

- **O que**: lista movida para `routes/_authenticated/terms/index.tsx` com `validateSearch` incluindo `mastery`; `index.tsx` com o esqueleto da tela "Revisar"; rota `review.tsx` (esqueleto); links atualizados (AppShell, voltar do detalhe, pós-captura, pós-importação); item "Revisar · N" (`summary.total` de `GET /review/session`); cabeçalho sem corte em 360 px (RF-020); handler MSW padrão da sessão.
- **Onde**: `frontend/src/routes/_authenticated/{index,review}.tsx`, `frontend/src/routes/_authenticated/terms/index.tsx`, `frontend/src/components/layout/AppShell.tsx`, `frontend/src/features/terms/search-params.ts`, `frontend/src/test/handlers.ts` e testes correspondentes.
- **Dependências**: T-009.
- **Critério de aceite**: RF-004 (navegação), RF-020; critério 12.
- **Testes**: Vitest — AppShell mostra "Revisar · N" e links para `/` e `/terms`; search params validam `mastery` (valor inválido → `all`); testes existentes da lista ajustados à nova rota. Checagem visual em 360 px.
- **Complexidade**: Baixa.

#### T-013 — "Revisar" e sessão básica

- **O que**: `ReviewHome` (três estados, §2.7); `ReviewSession` + `useReviewSession` (§3.3); `CardFront` com o trecho marcado; revelar por toque e espaço; `CardBack` (RF-006 itens 1–4 e 6, dica de reprocessar, L5); `GradeButtons` fixos embaixo com `format-interval.ts` (RN-017) e `GradeHelp` (RN-016); teclas 1–4; duração desde a exibição da frente; a resposta da nota troca o cartão sem carregamento; `card_stale`/`card_not_found` mostram a mensagem e recarregam a sessão; falha de rede mantém o verso aberto com a mensagem.
- **Onde**: `frontend/src/features/review/*`, `frontend/src/routes/_authenticated/{index,review}.tsx`.
- **Dependências**: T-010, T-012.
- **Critério de aceite**: RF-004 a RF-008, RN-016, RN-017; critérios 2, 3 e 6 (lado do cliente).
- **Testes**: Vitest + MSW — `format-interval` (59 min, 60 min → "1 h", 23 h, 1 d, 30 d, 31 d → "1 m", 11 m, 12 m → "1 a", 18 m → "1,5 a"); três estados da home; revelar por toque e por espaço; frente sem IPA e sem definição; botões só com o verso aberto; teclas 1–4 enviam rating, versão e duração; o próximo cartão vem da resposta (sem nova consulta); falha de rede mantém o verso e a mensagem; 409 e 404 mostram as mensagens e recarregam; dica de reprocessar exibida quando `reprocess_hint`.
- **Complexidade**: Alta.

#### T-014 — Desfazer, suspender, aviso e resumo

- **O que**: "Desfazer" (só a última nota; desaparece após nova nota; perdido ao recarregar); `CardMenu` discreto com "Suspender" (tira o cartão e busca a sessão); `LeechNotice` (RF-015) com link e Suspender; `SessionSummary` (RF-010, previsão, "Continuar revisando (N restantes)" → `/review?extend=true`); `StrengthBars`, `MasteryBadge`, `labels.ts`.
- **Onde**: `frontend/src/features/review/*`.
- **Dependências**: T-011, T-013.
- **Critério de aceite**: RF-003 (sessão), RF-009 a RF-012, RF-015, RN-014; critério 5.
- **Testes**: Vitest + MSW — desfazer volta à frente do mesmo cartão e some após nova nota; suspender exige abrir o menu e avança; aviso só com `leech`, com o número de lapsos; resumo com `card = null`; "Continuar" só com `beyond_limit > 0` e navega com `extend`; barras com `aria-label`/texto (nunca só cor), 0 a 5.
- **Complexidade**: Média.

#### T-015 — Lista, detalhe e fusão

- **O que**: `TermList` com rótulo e barras ao lado dos selos da E2; filtro "Domínio" no `TermListToolbar` (URL); `ReviewBlock` no `TermDetail` (rótulo, barras, próxima revisão em texto, lapsos, Suspender/Reativar via `PATCH`); `MergeBanner` com o aviso de descarte quando o termo absorvido tem cartão.
- **Onde**: `frontend/src/features/terms/{TermList,TermListToolbar,TermDetail}.tsx`, `frontend/src/features/review/{ReviewBlock.tsx,useCardMutations.ts}`, `frontend/src/features/enrichment/MergeBanner.tsx` e testes.
- **Dependências**: T-011, T-012, T-014.
- **Critério de aceite**: RF-013, RF-014, RF-016; edge case da fusão; critério 8.
- **Testes**: Vitest + MSW — termo "Em revisão" e "Processando" mostra os dois; sem cartão não mostra rótulo nem barras; "Suspenso" substitui o rótulo; filtro atualiza a URL e a consulta; textos da próxima revisão ("hoje", "amanhã", "em 4 dias", "atrasado há 3 dias", "Ainda não revisado", "Suspenso"); suspender e reativar no detalhe; banner de fusão com o aviso só quando há cartão.
- **Complexidade**: Média.

#### T-016 — Configurações de revisão

- **O que**: seção "Revisão" no `SettingsForm` com os 5 campos, explicações e mensagens da §2.7 (retenção digitada com vírgula, enviada como decimal).
- **Onde**: `frontend/src/features/settings/*`.
- **Dependências**: T-008, T-012.
- **Critério de aceite**: RF-017; critério 10.
- **Testes**: Vitest + MSW — carrega os padrões; validação no cliente com as mensagens exatas; 422 do servidor mapeado para o campo; "0,92" enviado como `0.92`.
- **Complexidade**: Baixa.

### 7.7 Fase F — Documentação e produção

#### T-017 — Documentação

- **O que**: ADR `0016-review-scheduling-and-session.md` (FSRS atrás do port com fuzz determinístico; sessão recalculada a cada resposta; domínio derivado na leitura; alternativas: sessão pré-montada no cliente, fuzz da lib, domínio gravado); índice `docs/adr/README.md`; `AGENTS.md` (tabela de decisões); `docs/project-overview.md` §9.2 (Card e ReviewLog como implementados; `user_settings` com os campos de revisão), §10.3 (limiares), §13 (rotas reais) e §15 (q10 resolvida); `docs/delivery-plan.md` (E3 concluída, após a T-018); `deploy/README.md` seção "Reprocessamento do backlog (E3)" (`docker compose -f compose.prod.yaml run --rm api python -m app.cli reenrich-legacy --dry-run`, execução, consulta de conferência `SELECT count(*) … prompt_version = 'enrich_term.v1' AND NOT edited_by_user`); `.env.example` conferido.
- **Onde**: arquivos citados.
- **Dependências**: T-001–T-016.
- **Critério de aceite**: documentação coerente com o código; links válidos.
- **Testes**: —
- **Complexidade**: Baixa.

#### T-018 — Deploy e validação em produção (operacional, com o usuário)

- **O que**: merge (deploy automático); conferir os cartões do backlog criados; reprocessar 1–2 termos manualmente e conferir o v2; `reenrich-legacy --dry-run` e depois a execução; acompanhar os ~2 dias de fila (limite de US$ 0,50/dia); uso real por 3 dias seguidos conferindo a previsão contra a tela do dia seguinte e a latência de `review_graded` nos logs (critérios 6 e 7); validar os 12 critérios; checkpoint da repaginação (repaginar ou seguir para a E4).
- **Onde**: produção.
- **Dependências**: T-001–T-017.
- **Critério de aceite**: critérios de aceite da §1.6 verificados em produção.
- **Testes**: verificação manual.
- **Complexidade**: Baixa.

### 7.8 Grafo de dependências

```
T-001 → T-002, T-003, T-004, T-005
T-005 → T-006 → T-007
T-001, T-005 → T-008
T-002, T-003, T-004, T-005, T-008 → T-009 → T-010 → T-011
T-009 → T-012 ; T-010, T-012 → T-013 ; T-011, T-013 → T-014
T-011, T-012, T-014 → T-015 ; T-008, T-012 → T-016
T-001..T-016 → T-017 → merge → T-018
```

## 8. Matriz de Rastreabilidade

### 8.1 Requisitos → tarefas

| Requisito | Tarefas |
|---|---|
| RF-001 | T-006 |
| RF-002 | T-005, T-002 |
| RF-003 | T-011, T-014, T-015 |
| RF-004 | T-009, T-012, T-013 |
| RF-005 | T-003, T-013 |
| RF-006 | T-003, T-009, T-013, T-014 |
| RF-007 | T-004, T-009, T-013 |
| RF-008 | T-010, T-013 |
| RF-009 | T-010, T-014 |
| RF-010 | T-002, T-014 |
| RF-011 | T-002, T-009, T-014 |
| RF-012 | T-002, T-009, T-013, T-014 |
| RF-013 | T-011, T-015 |
| RF-014 | T-011, T-012, T-015 |
| RF-015 | T-001, T-014 |
| RF-016 | T-011, T-015 |
| RF-017 | T-008, T-016 |
| RF-018 | T-006 |
| RF-019 | T-007, T-018 |
| RF-020 | T-012 |
| RN-001 | T-003, T-009, T-010 |
| RN-002 | T-003, T-013 |
| RN-003 | T-009 |
| RN-004 | T-004 |
| RN-005 | T-002, T-009 |
| RN-006 | T-002 |
| RN-007 | T-002, T-009, T-010 |
| RN-008 | T-002, T-005 |
| RN-009 | T-002 |
| RN-010 | T-002, T-009 |
| RN-011 | T-010, T-013 |
| RN-012 | T-001, T-010 |
| RN-013 | T-001, T-011 |
| RN-014 | T-001, T-014 |
| RN-015 | T-008, T-009, T-011 |
| RN-016 | T-013 |
| RN-017 | T-013 |
| RN-018 | T-005, T-006, T-009, T-011, T-015 |
| RN-019 | T-009, T-010, T-011 |
| Critérios de aceite 1–12 | T-018 |

### 8.2 Edge cases → tratamento

| Cenário | Tratamento | Tarefas |
|---|---|---|
| Nenhum cartão disponível hoje | `card = null`; "Tudo em dia. Amanhã: ~N cartões." | T-002, T-013 |
| Nenhum termo com cartão | `has_any_card = false`; mensagem e atalho para a captura | T-009, T-013 |
| Só passos de minutos vencendo em até 20 min | Antecipação; contados no `total` | T-002 |
| Revisões vencidas acima do limite | Avalanche, `beyond_limit`, "Continuar revisando" | T-002, T-014 |
| Limite de novos = 0 | Só revisões | T-002 |
| Revisado em outra aba | 409 `card_stale`; mensagem e recarga | T-010, T-013 |
| Termo excluído durante a sessão | 404 `card_not_found`; mensagem e recarga | T-010, T-013 |
| Termo vira `unrecognized` durante a sessão | Fora dos candidatos na próxima montagem | T-009 |
| Falha de rede ao gravar a nota | Verso aberto, mensagem, nova tentativa | T-013 |
| Desfazer após recarregar | Estado só no cliente | T-014 |
| Sessão atravessa a meia-noite | Contadores e vencimento pelo dia de `now` | T-002, T-009 |
| Frase sem a forma reconhecível | Sem marcação | T-003 |
| Sem frase de contexto e sem frases da IA | Frente só com o termo; todos os sentidos | T-003 |
| Ocorrência capturada depois do último processamento | Sem destaque, sem dica | T-003 |
| Termo editado com frases da IA sem sentido | Sem destaque, com dica | T-003, T-013 |
| Reprocessamento do backlog traz de volta frases da IA excluídas | Comportamento da E2 (troca das frases da IA) | T-007 |
| Reprocessamento do backlog com limite diário atingido | Orçamento da E2; continua no dia seguinte | T-007, T-018 |
| Fusão com os dois termos tendo cartão | Cascata apaga o do absorvido; aviso na confirmação | T-005, T-011, T-015 |
| Configuração fora da faixa | 422 com código; mensagens da §2.7 | T-008, T-016 |
| Limiar de dominado alterado | Domínio e barras derivados na leitura | T-011, T-015 |

## 9. Riscos e Pontos de Atenção

- **Fuzz próprio acoplado à lib**: usa `fsrs.scheduler.FUZZ_RANGES` e replica a fórmula de `_get_fuzzed_interval`. Versão fixada em `<7`; os testes da T-004 comparam a faixa com valores calculados à mão e quebram se a lib mudar.
- **Prévia × gravação**: iguais pela semente, exceto se a nota cruzar um limite de 24 h desde a última revisão entre a exibição e o toque (raro, diferença de ±1 dia).
- **Latência da nota (< 300 ms)**: cada resposta recalcula a sessão inteira. Volume pequeno (centenas a poucos milhares de cartões); medido pelo log `review_graded` na T-018. Se necessário, limitar a consulta de candidatos a vencidos até amanhã + novos.
- **Qualidade do sentido nas frases**: depende do prompt v2. Checagem manual na sessão 3 e `--dry-run` antes do gasto; termos ruins podem ser editados ou reprocessados.
- **Marcação por índice de caractere**: o backend calcula índices em code points; o JavaScript usa unidades UTF-16. Diverge só com caracteres fora do BMP (ex.: emoji) antes do termo; nesse caso, o frontend valida que `text.slice(start, end)` corresponde a uma das formas e, se não, exibe sem marcação.
- **Mudança de rota da lista**: favoritos e links antigos para `/` passam a abrir a revisão. Aceitável (uso pessoal).
- **Duração da sessão** (~8 s por cartão, ~10 min/dia): hipótese a validar no uso real.
- **Testes de concorrência** (nota simultânea) usam sessões com commit real e precisam limpar os dados, como `test_terms_concurrency.py`.
- **Deploy**: a migração `0004` roda antes da API nova; a API antiga não lê as tabelas novas. O worker antigo pode processar algum termo com o prompt v1 durante o deploy; o `reenrich-legacy` (idempotente) cobre esse caso.

## 10. Fora do Escopo Técnico

| Item | Motivo |
|---|---|
| Exercícios de escuta, lacuna e escrita; notas automáticas (`rating_source = auto`) | F-08 níveis 2–4 e E4; os enums já preveem a ampliação |
| Áudio/TTS, cartão de pronúncia, cartões de correção do diário | F-11 (E4), F-09, F-18 |
| Painel e estatísticas de revisão | F-12 |
| Otimização dos parâmetros do FSRS | Histórico já guardado (`review_logs`) para isso |
| Meta de duração da sessão | Os limites diários cumprem o papel |
| Adiantar um termo, estudar mais novos, desfazer além da última nota, resetar ou editar o agendamento | Fora do escopo do FRD |
| Cartão por sentido; frases completas como termo | Ideias I-03 e I-02 |
| Frases próprias no rodízio | Decisão do usuário (questão em aberto do FRD fechada) |
| Revisão offline, lembretes, notificações, gestos | q12 e fora do escopo do FRD |
| Polimento visual; tela inicial diferente por dispositivo | Repaginação após a E3 |
| Ações de reforço por IA para termos problemáticos | F-04/F-07 futuros |
| Testes E2E com Playwright | Adiados desde a E1 |
