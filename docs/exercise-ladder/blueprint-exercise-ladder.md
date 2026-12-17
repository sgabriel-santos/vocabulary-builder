# Blueprint Técnico — Escada de exercícios na revisão (F-08)

> Implementa o [FRD da escada de exercícios](frd-exercise-ladder.md) (versão 1.1). Branch `feat/F-08-exercise-ladder`, PR único ao fim.
> **Versão 1.0 (2026-12-16).**

## 1. Contexto

### 1.1 O que a funcionalidade resolve

Hoje todo cartão aparece na revisão como **reconhecimento**: o usuário vê o termo numa frase, tenta lembrar o significado, revela o verso e se autoavalia. A escada faz o exercício acompanhar a força da memória, medida pela estabilidade FSRS do cartão:

| Degrau | Estabilidade | Exercício |
|---|---|---|
| 1 | cartão novo ou < 7 d | **Múltipla escolha** (4 traduções curtas em pt-BR) |
| 2 | 7 d a < 21 d | **Escuta** e **reconhecimento**, alternados (começa pela escuta) |
| 3 | ≥ 21 d | **Lacuna** (frase nova com o termo escondido em 1 a 3 partes) |

O material (3 distratores por termo e frases de lacuna por cartão, com áudio) é gerado **antes**, pelo worker, só para cartões no degrau correspondente. Sem material pronto, o cartão aparece como reconhecimento. Múltipla escolha e lacuna têm correção automática **no servidor** e uma **nota sugerida**; a resposta nunca chega ao cliente antes de ele responder.

### 1.2 Decisões tomadas no blueprint

| # | Decisão | Motivo |
|---|---|---|
| D1 | **Invalidação por revisão**: `terms.enrichment_revision` (int, só cresce) sobe a cada mudança do enriquecimento (processamento com resultado, edição do enriquecimento, edição do texto do termo). O material grava a revisão de origem e só vale se ela for igual à atual. | Os casos de uso que mudam o enriquecimento não precisam conhecer o material; serve também de guarda contra mudança durante a chamada à IA. No termo, e não em `term_enrichments`, porque a linha do enriquecimento é apagada quando o termo vira `unrecognized` e recriada depois (o contador recomeçaria). |
| D2 | **Duas tabelas que são também itens da fila** (padrão do ADR 0014): `term_distractors` (uma por termo) e `gap_sentences` (várias por cartão), com `pending → generating → ready | failed` e `processing_id`. | Mesmo padrão de `audio_clips`; sem tabela genérica de jobs. |
| D3 | **Reconciliação** cria os itens pendentes e apaga os que não servem mais (como a do áudio), a cada `WORKER_POLL_SECONDS`. Cobre o backlog do deploy, descida de degrau, invalidação e retentativa sem gatilhos nos casos de uso. | Idempotente; nenhum caso de uso da E2/E3 precisa disparar geração. |
| D4 | Material `failed` é tentado de novo **no dia seguinte** (a reconciliação devolve à fila os `failed` de dias anteriores). | Evita retentativa em laço e gasto repetido; o cartão cai para reconhecimento até lá. |
| D5 | **Correção e resposta só no servidor.** O cartão chega só com a frente; a resposta, o verso, a dica e a troca para reconhecimento vêm de `POST /cards/{id}/exercise/reveal` e `/hint`. O servidor recalcula a nota sugerida ao gravar. | Preferência do usuário: a resposta não pode ser descoberta pela aba de rede. Custa uma ida ao servidor ao responder (~100–200 ms). |
| D6 | **Desfazer mantém a frase já gerada.** A frase usada volta a ser não usada; a lacuna sempre usa a **mais antiga** pronta e não usada; o worker só gera quando o cartão não tem **nenhuma** não usada. | Nada gerado é jogado fora; o desfazer reapresenta a mesma frase (RF-014). |
| D7 | Frases usadas ficam guardadas (o histórico as referencia, RF-013; o prompt recebe as últimas 5 do cartão para variar). O **áudio** só é mantido para as não usadas e a última usada de cada cartão. | Arquivos de áudio não crescem sem limite; o desfazer só alcança a última nota. |
| D8 | A IA devolve as partes da lacuna como **trechos** da frase; o servidor localiza as posições em ordem. "Outras formas válidas" = as da IA + forma canônica, flexões e texto do termo. A IA devolve também `dictionary_form`, que precisa coincidir com o termo (checagem objetiva de "forma do termo", RN-013). | Índices vindos da IA não são confiáveis; a forma de dicionário confirma que a frase treina o termo certo. |
| D9 | **Erro de digitação** = distância OSA (Damerau-Levenshtein restrita) ≤ 1, somada nas partes. No coreano, as sílabas são decompostas em componentes (NFD) antes de comparar. | É exatamente a definição da RN-008 (letra a mais, a menos, trocada ou vizinhas invertidas); a decomposição limita o erro a um componente da sílaba. |
| D10 | **Escuta respeita a reprodução automática de frases** (FRD 1.1): desligada, mostra o botão de tocar em destaque. | Decisão do usuário: o app não toca som num ambiente em que ele desligou o áudio. |
| D11 | Limiares em `EXERCISE_TIER2_DAYS=7` e `EXERCISE_TIER3_DAYS=21`; operações novas no registro de custo: `distractors`, `distractors_repair`, `gap_sentence`, `gap_sentence_repair` (a coluna tem 24 caracteres). | RN-001, RN-012. |
| D12 | Material com erro de configuração do LLM (chave ausente, modelo inválido) vira `failed` como qualquer falha, sem pausar a fila. | Igual ao enriquecimento; a retentativa diária (D4) basta. |
| D13 | A nota **nunca é recusada por causa do material**: se o material sumiu entre a resposta e a nota, a nota é gravada com `suggested_rating` nulo. Só o `reveal` e o `hint` recusam com `409 exercise_stale`. | Não perder a revisão do usuário por um detalhe interno. |

### 1.3 Arquitetura relevante (estado após a F-21)

- **Revisão (ADR 0016)**: sessão sem estado. `GET /review/session`, `POST /cards/{id}/reviews` (nota) e `POST /reviews/{id}/undo` recalculam a sessão a partir do banco (`application/review/session.py: get_session → build_card_view`) e devolvem o resumo e o próximo cartão completo. Concorrência por `cards.version` (`409 card_stale`). Fuzz do FSRS com semente `"{card_id}:{reps}"` (`schedule_seed`), também usada aqui para embaralhar as opções. `review_logs` guarda `state_before`/`state_after`; o desfazer restaura e apaga o log.
- **Cartão**: `cards` (`phase` learning/review/relearning, `reps` — `0` = novo —, `stability`, `front_cursor` para o rodízio da frente, `suspended`, `version`). Frente: `domain/review.select_front` (frases de contexto; sem elas, frases da IA; sem nenhuma, só o termo). Verso: `back_layout` (sentido em destaque = o da frase da frente).
- **Worker (ADR 0014)**: `workers/loop.py`, laço sequencial: enriquecimento → reconciliação do áudio (no máximo a cada `WORKER_POLL_SECONDS`) → um áudio. Reserva com `FOR UPDATE SKIP LOCKED` + `processing_id`; resultado gravado só se o `processing_id` bater.
- **LLM (ADR 0015)**: port `LLMProvider.generate_json(system, user, json_schema, history)`, Gemini; até 3 falhas transitórias com espera exponencial (`enrichment_retry_base_seconds`), uma chamada de reparo para resposta inválida (`RepairTurn`); cada chamada em `provider_call_logs` (base do limite diário por usuário, `application/enrichment/budget.py`). Prompts versionados: `prompts/<nome>_vN.md` + `.en.md`/`.ko.md` (`application/practice/prompt.py` é o modelo).
- **Áudio (ADR 0017/0018)**: `audio_clips` é o áudio e o item da fila; a reconciliação (`application/audio/reconcile.py: _desired_texts`) compara textos desejados com os clips; `audio_refs(db, user_id, voice, texts)` dá o estado de cada texto; voz por idioma (`voice_for`).
- **Frontend**: `features/review/` (`ReviewSession`, `useReviewSession`, `CardFront`, `CardBack`, `GradeButtons`, `useReviewHotkeys`), `features/audio/` (`useAutoplay`, `prefetch`, `AudioButton`, `SentenceAudio`), `lib/ime.ts` (Enter durante a composição do teclado coreano).

### 1.4 Stack e convenções

Python 3.14 + FastAPI + SQLAlchemy 2.0 async + psycopg 3 + Alembic + Pydantic v2; React + TypeScript strict + TanStack Router/Query + openapi-fetch; Tailwind v4 + shadcn/ui; Vitest + Testing Library + MSW; pytest (unit/integration/api) com testcontainers. Código, nomes e commits em inglês; documentação e interface em pt-BR. JSON da API em `snake_case`. `just lint`, `just typecheck`, `just test`; `just gen-client` depois de mudar rotas ou schemas (o CI falha em drift). Comentários só para o *porquê* não óbvio. **Nenhum teste chama o Gemini nem o Cloud TTS** (fakes em `tests/fakes/`). Nenhum texto do usuário nos logs.

### 1.5 Requisitos do FRD (resumo)

- **RF-001** exercício pelo degrau; **RF-002** reconhecimento como reserva; **RF-003** trocar para reconhecimento (sem penalidade, sem gastar material); **RF-004** fim comum (verso + 4 botões, sugerida destacada).
- **RF-005/006** múltipla escolha: termo + frase da frente + 4 opções embaralhadas; resultado na hora (certa verde, escolhida errada vermelha).
- **RF-007/008** escuta: só o áudio da frase da frente (toca sozinho se a reprodução automática de frases estiver ligada); revelar mostra termo, frase e verso; autoavaliação.
- **RF-009/010/011** lacuna: frase com 1–3 campos, tradução inteira com destaque; dica (1ª letra + nº de letras; coreano: 1ª sílaba); envio corrige e mostra certo/quase/errado, áudio da frase (autoplay conforme configuração), verso e sugerida. Antes do envio, sem áudio.
- **RF-012** sugerida destacada; teclas 1–4; Enter registra a sugerida. **RF-013** registrar exercício, troca, sugerida, resposta, dica, frase. **RF-014** desfazer reapresenta o mesmo exercício e material.
- **RF-015/016** gerar distratores (degrau 1) e frases de lacuna (degrau 3) em segundo plano, com áudio.
- **RN-001** degrau pela estabilidade (limiares em configuração, sem histerese, independe de `leech`/`mastered`); **RN-002** alternância no degrau 2 pela revisão anterior; **RN-003** quando cai para reconhecimento; **RN-004** opção certa = tradução do sentido em destaque (sem destaque: o mais frequente); **RN-005** distratores; **RN-006** frase de lacuna; **RN-007** sugerida da MC; **RN-008** correção e sugerida da lacuna; **RN-009/010** quando gerar; **RN-011** material guardado e descarte; **RN-012** prioridade e custo; **RN-013** validação; **RN-014** coreano; **RN-015** autoplay por exercício; **RN-016** isolamento.

## 2. Modelos de Dados

### 2.1 Domínio do exercício (`domain/review.py` e `domain/exercises.py`, sem I/O)

```python
# domain/review.py (ampliado)
class ExerciseType(StrEnum):
    MULTIPLE_CHOICE = "multiple_choice"
    LISTENING = "listening"
    RECOGNITION = "recognition"
    GAP = "gap"

# domain/exercises.py (novo)
class GapResult(StrEnum):
    CORRECT = "correct"
    CLOSE_FORM = "close_form"   # outra forma válida do termo
    CLOSE_TYPO = "close_typo"   # um erro de digitação
    WRONG = "wrong"

class MaterialStatus(StrEnum):
    PENDING = "pending"; GENERATING = "generating"; READY = "ready"; FAILED = "failed"

@dataclass(frozen=True)
class ExerciseConfig:
    tier2_days: int = 7      # RN-001
    tier3_days: int = 21

@dataclass(frozen=True)
class Availability:
    distractors: bool        # distratores prontos e vigentes (RN-003)
    listening: bool          # frente com frase e áudio pronto
    gap: bool                # frase de lacuna pronta, vigente, com áudio pronto

@dataclass(frozen=True)
class GapCheck:
    result: GapResult
    suggested: Rating

@dataclass(frozen=True)
class Segment:
    text: str | None         # trecho visível; None = lacuna
    blank: int | None        # índice da parte (0-based) quando é lacuna

DISTRACTOR_COUNT = 3
OPTION_COUNT = 4
GAP_PARTS_MIN, GAP_PARTS_MAX = 1, 3
GAP_ANSWER_MAX = 100          # caracteres por parte (FRD §5.1)
TYPO_MIN_LETTERS = 4          # RN-008 (inglês)
TYPO_MIN_SYLLABLES_KO = 2     # RN-008 (coreano)
PREVIOUS_GAP_SENTENCES = 5    # enviadas ao prompt (D7)
```

### 2.2 `terms` (alterada; migração `0010_exercise_ladder`)

| Campo | Tipo | Regra | Origem |
|---|---|---|---|
| `enrichment_revision` | `integer NOT NULL DEFAULT 0` | Sobe +1 em: `apply_result` (reconhecido **e** não reconhecido), `edit_enrichment`, `_on_text_edited`. Nunca diminui. | RN-011, D1 |

### 2.3 `term_distractors` (nova)

| Campo | Tipo | Regra | Origem |
|---|---|---|---|
| `id` | uuid PK (v7) | | |
| `user_id` | FK `users` `ON DELETE CASCADE` | dono do termo | RN-016 |
| `term_id` | FK `terms` `ON DELETE CASCADE`, **único** | um conjunto por termo | RN-005, RN-011 (excluir/fundir apaga) |
| `enrichment_revision` | int | revisão do termo na criação/reabertura | RN-011 |
| `status` | `String(16)`, `CHECK IN MaterialStatus` | | RF-015 |
| `attempts` | smallint ≥ 0 | falhas transitórias da última tentativa | |
| `processing_id` | uuid nulo | reserva | ADR 0014 |
| `queued_at` | timestamptz | | |
| `options` | JSONB nulo | lista de 3 textos quando `ready` | §5.2 do FRD |
| `model`, `prompt_version` | `String(64)`, `String(32)`, nulos | preenchidos ao ficar pronto | análise futura |
| `ready_at` | timestamptz nulo | | §5.2 |
| `last_error_code` | `String(64)` nulo | | |
| `created_at`, `updated_at` | `TimestampMixin` | `updated_at` usado na retentativa diária (D4) | |

Índice parcial da fila: `ix_term_distractors_queue (queued_at, id) WHERE status = 'pending'`.

### 2.4 `gap_sentences` (nova)

| Campo | Tipo | Regra | Origem |
|---|---|---|---|
| `id` | uuid PK (v7) | ordena "a mais antiga" junto com `created_at` | D6 |
| `user_id` | FK `users` cascade | | RN-016 |
| `card_id` | FK `cards` `ON DELETE CASCADE` | | RN-011 |
| `enrichment_revision` | int | | RN-011 |
| `status`, `attempts`, `processing_id`, `queued_at`, `last_error_code`, `model`, `prompt_version` | como em `term_distractors` | | RF-016 |
| `sense_index` | smallint nulo, ≥ 0 | sentido treinado (0-based em `payload.senses`) | RN-006 |
| `text` | `String(SENTENCE_MAX)` nulo | frase completa, quando `ready` | §5.3 |
| `parts` | JSONB nulo | `[[start, end], …]` em code points, 1 a 3, ordenados, sem sobreposição (calculados pelo servidor) | RN-006, RN-013 |
| `other_forms` | JSONB nulo | outras formas válidas (texto) devolvidas pela IA | RN-008 |
| `translation_pt` | `String(SENTENCE_TRANSLATION_MAX)` nulo | | RF-009 |
| `translation_highlight` | JSONB nulo | `[start, end]` do trecho do termo na tradução | RF-009 |
| `ready_at` | timestamptz nulo | | §5.3 |
| `used_at` | timestamptz nulo | nulo = não usada | RN-010 |
| `created_at`, `updated_at` | `TimestampMixin` | | |

Índices: fila `ix_gap_sentences_queue (queued_at, id) WHERE status = 'pending'`; `ix_gap_sentences_card_unused (card_id) WHERE used_at IS NULL`. **Sem índice único** de não usada (D6).

### 2.5 `review_logs` (alterada)

| Campo | Tipo | Regra | Origem |
|---|---|---|---|
| `exercise_type` | `CHECK` ampliado para os 4 valores | o apresentado **por último** (reconhecimento quando trocado) | RF-013, RN-002 |
| `switched` | bool `NOT NULL DEFAULT false` | trocou para reconhecimento | RF-013, RF-003 |
| `suggested_rating` | `String(8)` nulo, `CHECK IN Rating` | | RF-013 |
| `answer` | JSONB nulo | MC: `{"choice_index": int, "choice_text": str}`; lacuna: `{"parts": [str]}` | RF-013 |
| `hint_used` | bool nulo | só na lacuna | RF-013 |
| `gap_sentence_id` | FK `gap_sentences` `ON DELETE SET NULL`, nulo | frase da lacuna respondida (também quando trocada, para registro) | RF-013, RF-014 |

`front_kind`/`front_ref_id`: continuam a frente do rodízio para reconhecimento, múltipla escolha e escuta; **nulos na lacuna** (a frase é a de lacuna).

### 2.6 `provider_call_logs` (alterada)

`ProviderOperation` (em `domain/enrichment.py`) ganha `DISTRACTORS = "distractors"`, `DISTRACTORS_REPAIR = "distractors_repair"`, `GAP_SENTENCE = "gap_sentence"`, `GAP_SENTENCE_REPAIR = "gap_sentence_repair"`; o `CHECK` da coluna é recriado na migração. `term_id` = termo do material; `processing_id` = o da reserva; `processing_outcome` nulo (o material fica fora do custo médio por termo da E2, mas entra no gasto do dia).

### 2.7 Saída da IA (`domain/exercise_schema.py`, Pydantic estrito: `extra="forbid"`, `str_strip_whitespace=True`)

```python
class DistractorsOut(_Strict):
    distractors: list[str]   # exatamente 3, cada um 1..TRANSLATION_MAX

class GapSentenceOut(_Strict):
    sentence: str            # 1..SENTENCE_MAX
    parts: list[str]         # 1..3, cada um 1..60, na ordem em que aparecem
    translation_pt: str      # 1..SENTENCE_TRANSLATION_MAX
    translation_term: str    # trecho de translation_pt que traduz o termo
    dictionary_form: str     # forma de dicionário do termo escondido
    other_forms: list[str]   # 0..6, cada um 1..100
```

Validação completa na §6.6. Os JSON Schemas enviados ao provedor saem de `simplify_json_schema` (como no enriquecimento).

### 2.8 Configuração (`core/config.py`, `.env.example`, `deploy/README.md`)

| Variável | Padrão | Uso |
|---|---|---|
| `EXERCISE_TIER2_DAYS` | `7` | limiar do degrau 2 (RN-001) |
| `EXERCISE_TIER3_DAYS` | `21` | limiar do degrau 3 |

Validação no boot (`model_validator`): `0 < EXERCISE_TIER2_DAYS < EXERCISE_TIER3_DAYS`. `core/container.get_exercise_config(settings) -> ExerciseConfig`; `api/deps.ExerciseConfigDep`. O worker recebe a mesma configuração. A geração usa o mesmo `LLMProvider` do enriquecimento (`get_llm_provider`) e o mesmo `ProcessingConfig` (preços e espera das retentativas).

### 2.9 Mensagens da interface (pt-BR, em `features/review/labels.ts`)

| Chave | Texto |
|---|---|
| Pergunta da MC | "Qual é o significado?" |
| Trocar | "Trocar para reconhecimento" |
| Escuta, título | "Ouça a frase" |
| Escuta, revelar | "Revelar" (e "Toque para revelar" como dica visual) |
| Lacuna, dica | "Dica" |
| Lacuna, enviar | "Enviar" |
| Lacuna, certo | "Certo!" |
| Lacuna, outra forma | "Certo! Na frase, a forma é *{esperado}*" |
| Lacuna, digitação | "Quase! Era *{esperado}*" |
| Lacuna, errado | "A resposta era *{esperado}*" |
| Sugerida | rótulo "sugerida" no botão destacado |
| `exercise_stale` | "O cartão mudou. Carregando de novo." |
| Erro ao responder | "Não foi possível conferir a resposta. Tente de novo." |

`{esperado}` = as partes esperadas unidas por " … " quando há mais de uma (*gave … up*), ou a parte única.

## 3. Componentes e Módulos

### 3.1 Backend — novos

| Módulo | Responsabilidade | RF/RN |
|---|---|---|
| `domain/exercises.py` | `tier`, `desired_exercise`, `choose_exercise`, `in_steps`, `correct_option`, `shuffled_options`, `suggest_choice`, `normalize_answer`, `typo_units`, `osa_distance`, `check_gap`, `hint_mask`, `gap_segments`, `expected_display` | RN-001–RN-004, RN-007, RN-008, RN-014, RF-010 |
| `domain/exercise_schema.py` | `DistractorsOut`, `GapSentenceOut`, `ExerciseValidationError`, `validate_distractors`, `validate_gap_sentence` (→ `ValidatedGapSentence` com posições), `distractors_json_schema`, `gap_sentence_json_schema` | RN-005, RN-006, RN-013 |
| `adapters/db/models/exercise_material.py` | modelos `TermDistractors`, `GapSentence` | §2.3, §2.4 |
| `application/exercises/prompt.py` + `prompts/distractors_v1{,.en,.ko}.md`, `prompts/gap_sentence_v1{,.en,.ko}.md` | prompts versionados, `build_distractors_prompt`, `build_gap_prompt`, `prompt_version`, `repair_instruction` | RN-005, RN-006, RN-014 |
| `application/exercises/reconcile.py` | `reconcile_material(db, config, now)` | RF-015, RF-016, RN-009–RN-011, D3, D4 |
| `application/exercises/process.py` | `claim_next_material`, `run_material`, `store_*`, `process_next_material`, `reset_interrupted_material` | RF-015, RF-016, RN-012, RN-013 |
| `application/exercises/view.py` | `current_exercise(db, card, content, …)` → exercício e material do cartão; `exercise_view` para a sessão | RF-001–RF-002, RF-005, RF-007, RF-009, RN-001–RN-004 |
| `application/exercises/reveal.py` | `reveal_exercise`, `gap_hint` | RF-003, RF-006, RF-008, RF-010, RF-011, RN-007, RN-008 |
| `application/exercises/errors.py` | `ExerciseStale`, `GapSentenceNotFound` | §4.4 |

### 3.2 Backend — alterados

| Módulo | Mudança | RF/RN |
|---|---|---|
| `domain/review.py` | `ExerciseType` com 4 valores; `back_layout(…, highlight_sense: int | None = …)` para destacar o sentido da frase de lacuna | RF-013, RF-011 |
| `domain/enrichment.py` | 4 operações novas em `ProviderOperation` | RN-012 |
| `adapters/db/models/{term,review_log}.py` + `__init__.py` | campos da §2.2 e §2.5 | |
| `application/enrichment/process.py` (`apply_result`), `application/enrichment/edit.py`, `application/terms/update_term.py` (`_on_text_edited`) | `term.enrichment_revision += 1` | RN-011 |
| `application/review/session.py` | `build_card_view` monta o exercício (`view.py`); `get_session` recebe `exercise_config`; `_upcoming_audio` conforme o exercício do próximo cartão; extrai `card_parts(...)` (termo, frente, verso) reaproveitado pelo `reveal` | RF-001, RF-002 |
| `application/review/dto.py` | `ReviewCardView.exercise` (união) no lugar de `term`/`front`/`back`; visões de exercício e do `reveal` | §4.1 |
| `application/review/grade.py` | campos novos do log; sugerida recalculada; marca `used_at` | RF-013, RN-010, D13 |
| `application/review/undo.py` | devolve a frase como não usada | RF-014, D6 |
| `application/audio/reconcile.py` | conjunto desejado inclui frases de lacuna (§6.8) | RF-016, RN-012 |
| `workers/loop.py`, `workers/__main__.py` | material entre o enriquecimento e o áudio (§6.7) | RN-012 |
| `core/config.py`, `core/container.py`, `api/deps.py` | §2.8 | RN-001 |
| `api/v1/review.py`, `api/v1/schemas/review.py`, `api/v1/errors.py` | sessão com `exercise`; `reveal` e `hint`; nota com `exercise`; `exercise_stale` | §4 |
| `tests/factories.py`, `tests/fakes/llm.py` | fábricas de material e cartão em degrau; respostas roteirizadas do fake por operação | testes |

### 3.3 Frontend

| Arquivo | Mudança | RF/RN |
|---|---|---|
| `features/review/exercises/MultipleChoiceFront.tsx` (novo) | termo + frase + 4 opções; após a resposta, certa verde e errada vermelha | RF-005, RF-006 |
| `features/review/exercises/ListeningFront.tsx` (novo) | botão de tocar grande (0,75× disponível), "Revelar" | RF-007, RF-008 |
| `features/review/exercises/GapFront.tsx` (novo) | frase com 1–3 `<input>` inline, tradução com destaque, "Dica", "Enviar"; Enter/“próximo” passa de campo | RF-009, RF-010, critério 12 |
| `features/review/exercises/GapResult.tsx` (novo) | frase com o resultado, áudio da frase completa | RF-011 |
| `features/review/exercises/SwitchButton.tsx` (novo) | "Trocar para reconhecimento" | RF-003 |
| `features/review/exercises/useExerciseActions.ts` (novo) | mutações `reveal` e `hint`, tratamento de `card_stale`/`exercise_stale`/`card_not_found` | §4.2, §4.3 |
| `features/review/useReviewSession.ts` | fase do cartão (`front` → `answered`), resultado do `reveal`, `switched`, `hintUsed`, payload `exercise` da nota | RF-003, RF-004, RF-013 |
| `features/review/ReviewSession.tsx` | renderiza a frente por tipo e o fim comum (resultado + verso + botões) | RF-001, RF-004 |
| `features/review/CardFront.tsx`, `CardBack.tsx` | recebem `term`/`front`/`back` (não o cartão inteiro) | |
| `features/review/GradeButtons.tsx` | prop `suggested`: botão destacado com o rótulo "sugerida" | RF-012 |
| `features/review/useReviewHotkeys.ts` | espaço revela só no reconhecimento e na escuta; Enter registra a sugerida; nada com foco num campo | RF-012 |
| `features/audio/useAutoplay.ts` | `mode`: `term_and_front` (reconhecimento, MC), `front_only` (escuta), `none` (lacuna); novo `useAutoplayAfterAnswer` para o áudio da lacuna | RN-015, RF-011 |
| `features/review/labels.ts`, `session-query.ts`, `test-data.ts`, `src/test/handlers.ts` | textos da §2.9, tipos e dados de teste | |

### 3.4 Infra, configuração e documentação

- `.env.example` e `deploy/README.md` (variáveis da §2.8).
- `docs/adr/0014-…` (atualização F-08: material como item da fila, reconciliação, prioridade), `docs/adr/0016-…` (atualização F-08: exercício recalculado na sessão, `reveal`/`hint`, resposta só no servidor), `docs/adr/0015-…` (operações e prompts novos).
- `docs/project-overview.md` (q9 resolvida, F-08 implementada sem a produção escrita), `docs/delivery-plan.md` (bloco em espera), `AGENTS.md` (linhas dos ADRs 0014 e 0016, se o texto mudar).

## 4. Interfaces

Todos os endpoints exigem sessão (`401` sem ela) e só enxergam cartões do usuário (`404 card_not_found` para cartão de outro usuário, RN-016).

### 4.1 Sessão (`GET /review/session`, e o `session` da nota e do desfazer) — alterada

`ReviewCard` passa a ser:

```jsonc
{
  "card_id": "…", "version": 7,
  "leech": null,
  "intervals": {"again": 60, "hard": 600, "good": 86400, "easy": 345600},
  "exercise": { "type": "…", … }   // união discriminada por "type"
}
```

| `type` | Campos | Nunca contém |
|---|---|---|
| `recognition` | `term` (`ReviewTermRef`), `front` (`CardFront` nulo), `back` (`CardBack`) | — (como hoje) |
| `multiple_choice` | `term`, `front`, `options: [str, str, str, str]` | o índice certo, o verso |
| `listening` | `front_audio` (`AudioRefOut`) | termo, texto da frase, verso |
| `gap` | `gap_sentence_id`, `segments: [{text, blank}]`, `blank_count`, `translation_pt`, `translation_highlight: [start, end] | null` | termo, verso, partes, áudio |

`upcoming_audio`: do próximo cartão provável, conforme o exercício dele — reconhecimento e MC: termo e frente; escuta: frente; lacuna: nada.

### 4.2 `POST /cards/{card_id}/exercise/reveal` — novo

Entrada (discriminada por `kind`; todas levam `version: int ≥ 1`):

| `kind` | Campos extras | Exige exercício atual |
|---|---|---|
| `choice` | `choice_index: 0..3` | `multiple_choice` |
| `gap` | `gap_sentence_id`, `parts: list[str]` (1..3 itens, cada ≤ 100 caracteres), `hint_used: bool` | `gap` com esse id; `len(parts) == nº de partes` (senão `422`) |
| `listening` | — | `listening` |
| `switch` | — | `multiple_choice`, `listening` ou `gap` |

Saída (`ExerciseRevealResponse`):

```jsonc
{
  "term": {…}, "front": {…} | null, "back": {…},          // sempre (verso do cartão)
  "correct_index": 2 | null,                              // choice
  "result": "correct" | "close_form" | "close_typo" | "wrong" | null,   // gap
  "expected_parts": ["gave", "up"] | null,                // gap
  "suggested_rating": "good" | null,                      // choice e gap
  "gap_audio": {…AudioRefOut} | null                      // gap
}
```

- No `gap`, `front` é nulo e `back` destaca o sentido da frase de lacuna (`highlight_sense = gap.sense_index`), com `sentence_translation` nulo (a tradução já está na tela).
- No `switch` e no `listening`, `term`/`front`/`back` são os do reconhecimento (frente do rodízio).
- **Sem efeito colateral**: nada é gravado; a nota grava (§4.4).

Erros: `404 card_not_found`; `409 card_stale` (versão diferente ou cartão suspenso); `409 exercise_stale` (o exercício recalculado não bate com o `kind`, ou o id da frase difere); `422` (validação).

### 4.3 `POST /cards/{card_id}/exercise/hint` — novo

Entrada: `{version, gap_sentence_id}`. Saída: `{"hints": ["g___", "u_"]}` (§6.4). Erros como no `reveal`. Sem efeito colateral (o uso da dica vai no `reveal` e na nota).

### 4.4 `POST /cards/{card_id}/reviews` (nota) — alterada

`GradeRequest` ganha `exercise` (opcional; ausente = reconhecimento sem troca, compatível com os testes atuais):

```jsonc
"exercise": {
  "presented": "multiple_choice" | "listening" | "recognition" | "gap",
  "switched": false,
  "choice_index": 1,                 // MC respondida
  "gap_sentence_id": "…",            // lacuna (respondida ou trocada)
  "parts": ["gave", "up"],           // lacuna respondida (cada ≤ 100, 1..3 itens)
  "hint_used": true
}
```

Comportamento (§6.5): grava o log com os campos da §2.5; sugerida recalculada pelo servidor; marca a frase de lacuna como usada quando respondida (não trocada). Erros: os atuais (`404`, `409 card_stale`, `422`). **Nunca** `exercise_stale` (D13).

### 4.5 `POST /reviews/{review_id}/undo` — comportamento ampliado

Além do atual: se o log tem `gap_sentence_id` e não foi trocado, `used_at = NULL` nessa frase. A sessão devolvida recalcula o exercício (mesmo exercício e mesmo material, §5.3).

### 4.6 Códigos de erro novos

| Código | HTTP | Quando |
|---|---|---|
| `exercise_stale` | 409 | `reveal`/`hint` com exercício ou frase que não são mais os atuais |

### 4.7 Worker

Sem interface externa. Logs: `material_reconciled` (contagens), `material_generated` (`kind`, `term_id`/`card_id`, `cost_usd`, `latency_ms`), `material_failed` (`kind`, `error_code`), `material_result_discarded`, `material_paused_by_daily_limit`. Nunca o texto gerado nem respostas do usuário.

## 5. Gestão de Estado

### 5.1 Degrau (derivado, nunca gravado)

`tier(reps, stability, config)` a cada leitura (§6.1). Mudar `EXERCISE_TIER*_DAYS` e reiniciar `api` e `worker` reclassifica tudo. Descer de degrau só acontece por Again (a estabilidade do FSRS só cai com Again).

### 5.2 Material

| Item | Estados | Quem muda |
|---|---|---|
| Distratores | `pending → generating → ready | failed`; `failed` (dia anterior) → `pending`; revisão antiga → reaberto como `pending` com a revisão nova | reconciliação, worker |
| Frase de lacuna | `pending → generating → ready | failed`; `ready` + `used_at` (usada) ⇄ não usada (desfazer) | reconciliação, worker, nota, desfazer |

Guardas:
- O worker grava só se a linha ainda existir com o mesmo `processing_id` **e** `terms.enrichment_revision` for igual à da reserva; senão descarta o resultado (a linha volta para `pending` se ainda existir; a reconciliação acerta a revisão).
- A reconciliação **nunca** apaga linha `generating` (está reservada); só `pending`, `failed` e `ready` conforme §6.7.
- A nota marca `used_at` com `UPDATE … WHERE id = :id AND card_id = :card AND used_at IS NULL` na mesma transação que trava o cartão (`SELECT … FOR UPDATE`).

### 5.3 Apresentação (cliente; o servidor recalcula a cada chamada)

```
front ──(MC: opção | lacuna: enviar | escuta: revelar)──► reveal → answered ──(nota)──► próximo cartão
front ──(trocar)──► reveal(switch) → front do reconhecimento ──(revelar local)──► answered
front(reconhecimento) ──(revelar local)──► answered
answered ──(nota)──► próximo; próximo ──(desfazer)──► cartão anterior com o mesmo exercício e material
```

O exercício é determinístico pelo estado do cartão, pelo último log e pelo material:
- **MC**: mesmas opções e mesma ordem enquanto `reps` não muda (semente `card_id:reps`); o desfazer restaura `reps`.
- **Escuta/reconhecimento**: o desfazer apaga o log, então a "revisão anterior" volta a ser a mesma.
- **Lacuna**: a apresentada é a mais antiga não usada; o desfazer devolve a usada, que é mais antiga que qualquer frase gerada depois.

### 5.4 Concorrência

| Situação | Tratamento |
|---|---|
| Duas abas: nota numa, `reveal` na outra | `409 card_stale` (versão); o cliente recarrega |
| Enriquecimento editado entre a sessão e o `reveal` | o exercício recalculado muda → `409 exercise_stale` |
| Enriquecimento editado entre o `reveal` e a nota | a nota é gravada; sugerida recalculada com o material guardado (a frase continua na tabela) ou nula (D13) |
| Worker gerando quando o termo é editado | guarda de revisão descarta o resultado |
| Cartão excluído (termo excluído/fundido) durante a geração | linha apagada em cascata; `update` guardado não encontra nada; resultado descartado |
| Reinício do worker durante uma geração | `reset_interrupted_material` devolve `generating → pending` na partida |

## 6. Lógica de Negócio

### 6.1 Degrau e escolha do exercício (`domain/exercises.py`; RN-001 a RN-003)

```python
def tier(reps: int, stability: float | None, config: ExerciseConfig) -> int:
    if reps == 0 or stability is None or stability < config.tier2_days:
        return 1
    return 2 if stability < config.tier3_days else 3

def desired_exercise(tier: int, last: ExerciseType | None) -> ExerciseType:
    if tier == 1: return ExerciseType.MULTIPLE_CHOICE
    if tier == 3: return ExerciseType.GAP
    return ExerciseType.RECOGNITION if last == ExerciseType.LISTENING else ExerciseType.LISTENING

def choose_exercise(tier, last, availability: Availability) -> ExerciseType:
    desired = desired_exercise(tier, last)
    ok = {MULTIPLE_CHOICE: availability.distractors, LISTENING: availability.listening,
          GAP: availability.gap, RECOGNITION: True}[desired]
    return desired if ok else ExerciseType.RECOGNITION

def in_steps(reps: int, phase: Phase) -> bool:          # RN-007/RN-008
    return reps == 0 or phase in (Phase.LEARNING, Phase.RELEARNING)
```

`last` = `exercise_type` do log mais recente do cartão (`ORDER BY reviewed_at DESC, id DESC LIMIT 1`); uma escuta trocada foi gravada como `recognition` (RN-002).

Disponibilidade (`application/exercises/view.py`):
- `distractors`: linha `term_distractors` do termo com `status = ready` e `enrichment_revision = terms.enrichment_revision`.
- `listening`: `content.choice` não nulo e `audio_refs(choice.text).status == READY`.
- `gap`: a frase mais antiga (`ORDER BY created_at, id`) do cartão com `status = ready`, `used_at IS NULL`, revisão vigente **e** áudio pronto; se a mais antiga não tem áudio pronto, tenta a seguinte.

### 6.2 Múltipla escolha (RN-004, RN-007)

```python
def correct_option(senses: Sequence[SenseContent], highlighted: int | None) -> str:
    index = highlighted if highlighted is not None else 0   # 0 = mais frequente (prompt v4)
    return senses[index].translation_pt

def shuffled_options(correct: str, distractors: Sequence[str], seed: str) -> tuple[list[str], int]:
    options = [correct, *distractors]
    random.Random(seed).shuffle(options)
    return options, options.index(correct)

def suggest_choice(is_correct: bool, steps: bool) -> Rating:
    if not is_correct: return Rating.AGAIN
    return Rating.GOOD if steps else Rating.HARD
```

`highlighted` = `back_layout(...).highlighted_sense` da frente do rodízio (o mesmo sentido em destaque no verso). Semente = `schedule_seed(card)`. A validação (§6.6) impede distrator igual a uma tradução e toda edição sobe a revisão, mas por segurança: se a tradução certa coincidir (normalizada) com um distrator, a MC cai para reconhecimento (`availability.distractors = False`).

### 6.3 Correção da lacuna (RN-008, RN-014)

```python
def normalize_answer(text: str, language: Language) -> str:
    t = unify_quotes(nfc(text)).casefold()
    t = "".join(" " if unicodedata.category(c).startswith("P") else c for c in t)
    t = collapse_ws(t).strip()
    return t.replace(" ", "") if language == Language.KO else t   # espaçamento livre no coreano

def typo_units(text: str, language: Language) -> str:
    # coreano: sílabas Hangul decompostas em componentes (NFD); inglês: o próprio texto
    return unicodedata.normalize("NFD", text) if language == Language.KO else text

def osa_distance(a: str, b: str) -> int: ...   # inserção, remoção, troca, transposição de vizinhas

def check_gap(expected: Sequence[str], others: Collection[str], answer: Sequence[str],
              *, hint_used: bool, steps: bool, language: Language) -> GapCheck:
    exp = [normalize_answer(p, language) for p in expected]
    ans = [normalize_answer(p, language) for p in answer]
    if ans == exp:
        result, rating = GapResult.CORRECT, (Rating.HARD if hint_used else Rating.GOOD)
    elif " ".join(a for a in ans if a) in {normalize_answer(o, language) for o in others}:
        result, rating = GapResult.CLOSE_FORM, Rating.HARD
    elif _is_typo(exp, ans, language):
        result, rating = GapResult.CLOSE_TYPO, Rating.HARD
    else:
        result, rating = GapResult.WRONG, Rating.AGAIN
    if steps and rating == Rating.HARD:
        rating = Rating.GOOD
    return GapCheck(result, rating)

def _is_typo(exp, ans, language) -> bool:
    joined = "".join(exp)
    if language == Language.KO:
        if sum(1 for c in joined if "가" <= c <= "힣") < TYPO_MIN_SYLLABLES_KO: return False
    elif sum(1 for c in joined if c.isalpha()) < TYPO_MIN_LETTERS:
        return False
    total = sum(osa_distance(typo_units(e, language), typo_units(a, language)) for e, a in zip(exp, ans))
    return total <= 1
```

- `others` = `gap.other_forms` ∪ {`payload.canonical_form`, `*payload.inflections`, `term.text`}. No coreano, a forma de dicionário (= canônica) entra por aí (RN-014).
- Em branco: `ans` = `[""]` → não é igual, não está nas formas, distância grande → `WRONG`.
- Romanização no coreano: letras latinas nunca coincidem nem ficam a 1 componente de distância → `WRONG` (RN-014).
- No coreano, `normalize_answer` tira os espaços: `"안들어요"` vale `"안 들어요"`.
- Os limites (`TYPO_MIN_*`) podem ser calibrados na implementação, registrando a nota de ajuste.

### 6.4 Dica e segmentos (RF-009, RF-010)

```python
def hint_mask(part: str, language: Language) -> str:
    # mantém espaços; inglês: 1ª letra + "_" por letra restante; coreano: 1ª sílaba + "_" por sílaba restante
    # "gave" → "g___"; "up" → "u_"; "포기했어요" → "포____"; "안 들어요" → "안 __"

def gap_segments(text: str, parts: Sequence[tuple[int, int]]) -> list[Segment]:
    # "Don't give it up now" com parts [(6,10),(14,16)] →
    # [Segment("Don't ", None), Segment(None, 0), Segment(" it ", None), Segment(None, 1), Segment(" now", None)]

def expected_display(text: str, parts) -> list[str]:   # textos das partes na frase
```

### 6.5 Nota com exercício (`application/review/grade.py`; RF-013, RN-010, D13)

```
card = load_owned_card(for_update)        # como hoje; card_stale
before = card_state(card); content = load_card_content(card)
ex = body.exercise or Exercise(presented=RECOGNITION, switched=False)
logged_type = RECOGNITION if ex.switched else ex.presented
suggested = None; answer = None; gap_id = None; hint = None
if ex.presented == MULTIPLE_CHOICE and not ex.switched and ex.choice_index is not None:
    options, correct = mc_material(card, content)          # None se os distratores não valem mais
    if options: suggested = suggest_choice(ex.choice_index == correct, in_steps(before))
                answer = {"choice_index": ex.choice_index, "choice_text": options[ex.choice_index]}
if ex.presented == GAP and ex.gap_sentence_id:
    gap = gap_sentence do cartão com esse id (status ready) ou None
    gap_id = gap.id if gap else None
    if gap and not ex.switched and ex.parts is not None:
        hint = ex.hint_used; answer = {"parts": ex.parts}
        if len(ex.parts) == len(gap.parts): suggested = check_gap(...).suggested
        UPDATE gap_sentences SET used_at = now WHERE id = gap.id AND used_at IS NULL
# FSRS, apply_grade, versão: como hoje (a nota do usuário manda, não a sugerida)
log = ReviewLog(..., exercise_type=logged_type, switched=ex.switched, suggested_rating=suggested,
                answer=answer, hint_used=hint, gap_sentence_id=gap_id,
                front_kind/front_ref_id = None se logged_type == GAP senão os da frente)
```

`in_steps(before)` usa o estado **antes** da nota (o mesmo que o `reveal` usou).

### 6.6 Validação da resposta da IA (`domain/exercise_schema.py`; RN-005, RN-006, RN-013)

**Distratores** — `validate_distractors(raw, *, term_text, translations) -> list[str]`:
1. JSON válido no schema (§2.7), exatamente 3.
2. `key(x) = normalize_answer(x, EN)` (pt-BR, casefold, sem pontuação): as 3 chaves são distintas e não vazias.
3. Proibidas: `key` de cada `translations[i]` **e** de cada pedaço dela separado por `,` ou `;`, e `key(term_text)`. Nenhum distrator pode ter chave proibida.

**Frase de lacuna** — `validate_gap_sentence(raw, *, language, term_text, canonical_form, existing_sentences) -> ValidatedGapSentence`:
1. JSON válido no schema; 1 a 3 partes.
2. Localização em ordem: para cada parte, procura a partir do fim da anterior, sensível a maiúsculas; inglês com fronteira de palavra (lookarounds, como `find_highlight`), coreano por substring. Não encontrada → erro `"parts[i] not found in sentence after parts[i-1]"`.
3. Nenhuma parte cobre a frase inteira; partes não se sobrepõem (garantido pela busca em ordem).
4. `translation_term` aparece em `translation_pt` (casefold) → `translation_highlight`.
5. `normalize_term(dictionary_form)` ∈ {`normalize_term(canonical_form)`, `normalize_term(term_text)`}; senão erro `"dictionary_form must be the term"`.
6. A frase não é igual (`normalize_answer`) a nenhuma de `existing_sentences` (exemplos, frases próprias, frases de contexto, frases de lacuna anteriores do cartão).

Mensagens de erro em inglês (vão para a chamada de reparo, `format_validation_errors` + as checagens acima). Erro de validação → uma chamada de reparo; inválida de novo → `failed` (RN-013, como a RN-008/RN-009 da E2).

### 6.7 Reconciliação e geração (`application/exercises/{reconcile,process}.py`; RN-009 a RN-012)

**Reconciliação** (uma transação; a cada `WORKER_POLL_SECONDS`, antes da do áudio):

```
elegível(card) = não suspenso AND term.status != 'unrecognized' AND existe term_enrichments
tier1(card)    = reps = 0 OR stability < T2
tier3(card)    = reps > 0 AND stability >= T3

-- distratores (um por termo; cartão skill=meaning)
desejados = termos com cartão elegível e tier1
para cada desejado:
   sem linha                     → INSERT pending (revisão atual)
   linha com revisão antiga e status != generating → UPDATE pending, revisão atual, options/model/... = NULL, attempts = 0
   linha failed com updated_at < início do dia (Brasília) → UPDATE pending, attempts = 0
linhas pending de termos não desejados → DELETE        (RN-009: não gasta com quem saiu do degrau)
linhas com revisão antiga de termos não desejados (status != generating) → DELETE   (inválidas, RN-011)

-- frases de lacuna (por cartão)
DELETE não usadas (used_at IS NULL) com revisão antiga e status != generating      (RN-011)
DELETE pending de cartões não (elegível AND tier3)
UPDATE failed (revisão atual, não usadas, de cartões elegíveis tier3) com updated_at < início do dia → pending, attempts = 0
   (nota da sessão 3: sem o filtro de cartão desejado, um `failed` de cartão que saiu do degrau virava `pending` e podia ser gerado antes do próximo DELETE)
cartões elegíveis tier3 sem nenhuma não usada com revisão atual (qualquer status) → INSERT pending
```

Cartões que saem do degrau 3 **mantêm** a frase `ready` não usada (RN-011); distratores `ready` vigentes ficam mesmo fora do degrau 1.

**Reserva** (`claim_next_material`): no limite diário (subconsulta de gasto igual à do `claim_next` da E2, por `user_id`), o pendente cujo cartão vence primeiro:

```
d = term_distractors pending JOIN cards (term_id, skill=meaning) ORDER BY cards.due_at, d.id LIMIT 1 FOR UPDATE OF d SKIP LOCKED
g = gap_sentences pending JOIN cards ORDER BY cards.due_at, g.id LIMIT 1 FOR UPDATE OF g SKIP LOCKED
escolhido = o de menor due_at (empate: distratores)
status = generating; processing_id = uuid7; monta o prompt (§6.9) na mesma transação; commit
```

**Geração** (`run_material`, fora de transação, igual a `run_processing` da E2): antes de cada chamada confere o limite (atingido → volta a `pending`, log `material_paused_by_daily_limit`); `LLMTransientError` até 3 → `failed`; `LLMConfigError` → `failed`; inválida → reparo uma vez → `failed`. Cada chamada em `provider_call_logs` (§2.6).

**Gravação** (`store_distractors`/`store_gap_sentence`): numa transação, `SELECT enrichment_revision FROM terms WHERE id = :term FOR SHARE`; se diferente da reserva → linha volta a `pending` (se ainda existir), log `material_result_discarded`. Senão `UPDATE … WHERE id AND processing_id` com o conteúdo, `status = ready`, `ready_at`, `model`, `prompt_version`, `processing_id = NULL`. Linha sumiu → descarta.

**Laço do worker** (`workers/loop.py`):

```
while not stop:
    if process_next (enriquecimento): continue
    if reconciliação vencida: reconcile_material; reconcile_audio
    if process_next_material: continue          # material antes do áudio (RN-012)
    áudio (como hoje)
```

Na partida: `reset_interrupted_material` (`generating → pending`, `processing_id = NULL`) junto com os resets atuais.

### 6.8 Áudio das frases de lacuna (`application/audio/reconcile.py`; RF-016, D7)

O conjunto desejado ganha:

```sql
SELECT t.user_id, t.language, g.text
FROM gap_sentences g JOIN cards c ON c.id = g.card_id JOIN terms t ON t.id = c.term_id
WHERE g.status = 'ready' AND (g.used_at IS NULL OR g.id = (
    SELECT g2.id FROM gap_sentences g2 WHERE g2.card_id = g.card_id AND g2.used_at IS NOT NULL
    ORDER BY g2.used_at DESC, g2.id DESC LIMIT 1))
```

O áudio usa a voz do idioma do termo e todas as regras da E4 (trava mensal, falhas, custo, limpeza). Sem áudio pronto, a lacuna não é apresentada (RN-003).

### 6.9 Prompts (`application/exercises/prompts/`; RN-005, RN-006, RN-014)

Estrutura igual à da prática: `<nome>_v1.md` (base, com `{language_name}`) + `<nome>_v1.<lang>.md` (seção do idioma); `prompt_version(kind, language)` = `"distractors.v1.en"`, `"gap_sentence.v1.ko"` etc.

**Distratores** — mensagem do usuário:
```
Language: English
Term: give up (phrasal_verb)
Senses (do not use any of these meanings or their synonyms):
1. (phrasal verb) to stop trying — desistir
2. (phrasal verb) to stop a habit — largar, parar de
```
Base: 3 traduções curtas em pt-BR, mesmo tipo gramatical do termo, plausíveis para quem não conhece o termo, erradas para **todos** os sentidos listados, sem sinônimos deles, sem repetir, no mesmo formato e tamanho das traduções certas (para não denunciar a resposta pelo formato). Coreano: idem, opções sempre em pt-BR, sem romanização.

**Frase de lacuna** — mensagem do usuário:
```
Language: English
Learner level (CEFR): B1
Learner interests: …
Term: give up (phrasal_verb)
Target sense: (phrasal verb) to stop trying — desistir
Other senses: …
Avoid these sentences (do not repeat or paraphrase closely):
- <exemplos da IA, frases próprias, frases de contexto>
Previous gap sentences for this card (vary structure; if the term can be split, alternate joined/split forms):
- Don't give it up now. [parts: give | up]
- …
```
Base: frase nova, natural, adequada ao nível e aos interesses, com o termo no sentido-alvo numa forma natural (flexionada se preciso); `parts` = os trechos **exatos** do termo na frase, na ordem (1 a 3; quando o termo admite palavra no meio, alternar entre junta e separada ao longo das gerações, considerando as anteriores); `translation_pt` = a frase inteira em pt-BR; `translation_term` = o trecho exato da tradução que corresponde ao termo; `dictionary_form` = forma de dicionário do termo; `other_forms` = outras formas do termo que também caberiam como resposta (ex.: *give up*, *giving up*). Coreano (`.ko.md`): esconder só a forma do termo, partículas e palavras que não fazem parte do termo ficam fora das partes; `dictionary_form` é a forma de dicionário (ex.: 포기하다); `other_forms` inclui a forma de dicionário e as conjugações que também caberiam.

Sentido-alvo (RN-006): o `sense_index` da **próxima** frente do rodízio no momento da reserva: `select_front(card.front_cursor, …)`; sem sentido associado (ou sem frente), o sentido 0. Gravado em `gap_sentences.sense_index`.

### 6.10 Montagem do cartão e do `reveal` (`application/exercises/{view,reveal}.py`)

```
current_exercise(db, card, content, settings, config, audio_config) -> CurrentExercise
    t = tier(card.reps, card.stability, config)
    last = último log do cartão
    distractors = linha vigente pronta (se t == 1)
    gap = frase apresentável (se t == 3)
    listening = (t == 2) and frente com áudio pronto
    type = choose_exercise(t, last, Availability(...))
    retorna type + material (opções/índice certo, frase de lacuna) — o índice certo fica só no servidor

build_card_view: monta a união da §4.1 a partir de CurrentExercise e de card_parts(...)
reveal_exercise:
    card = load_owned_card (sem trava); versão/suspenso → CardStale
    cur = current_exercise(...)
    valida kind × cur.type (e gap_sentence_id) → ExerciseStale
    monta a saída da §4.2 (choice: suggest_choice; gap: check_gap + expected + gap_audio)
gap_hint: mesmas checagens; hints = [hint_mask(p) for p in expected_display(...)]
```

### 6.11 Frontend: fluxo do cartão (`useReviewSession` e `ReviewSession`)

```
estado por cardKey: phase ("front" | "answered"), reveal (resposta do servidor | null),
                    switched, hintUsed, chosenIndex, gapParts
recognition:  front → (toque/espaço) answered, verso do próprio cartão
MC:           tocar opção → reveal(choice) → answered (opções coloridas + verso + sugerida)
listening:    "Revelar"/espaço → reveal(listening) → answered (termo + frase + verso)
gap:          enviar → reveal(gap) → answered (GapResult + áudio + verso + sugerida); "Dica" → hint
trocar:       reveal(switch) → switched = true; renderiza o reconhecimento com os dados do reveal
nota:         grade.mutate({..., exercise: {presented, switched, choice_index, gap_sentence_id, parts, hint_used}})
erros do reveal/hint: card_stale → toast STALE + refetch; exercise_stale → toast + refetch;
                      card_not_found → toast DELETED + refetch; outros → mensagem de erro, tentar de novo
```

- `duration_ms` continua do aparecimento da frente até a nota.
- `GradeButtons suggested={reveal?.suggested_rating}`; Enter (fora de campo de texto, com `phase = answered`) registra a sugerida; sem sugerida, Enter não faz nada.
- Lacuna: cada `<input>` com `enterKeyHint="next"` (último: `"send"`), `autoCapitalize="off"`, `autoCorrect="off"`, `spellCheck={false}`, `lang` do idioma, `maxLength={100}`; Enter fora da composição (`preventImeEnter`) vai para o próximo campo ou envia; foco no 1º campo ao aparecer. Depois do envio, os campos ficam só leitura e o foco sai deles (para o Enter da sugerida funcionar).
- Autoplay (RN-015): reconhecimento e MC como hoje; escuta: só a frase da frente, se `autoplay_sentence`; lacuna: nada na frente; ao ficar `answered`, `useAutoplayAfterAnswer(gap_audio)` toca se `autoplay_sentence`. Desbloqueio do áudio (iOS) sem mudança.
- Prefetch: os áudios do cartão atual conforme o tipo (nunca o da lacuna antes da resposta) e `upcoming_audio`.

## 7. Tarefas de Implementação

Em todas as tarefas: `just lint`, `just typecheck` e os testes relevantes passam; tarefas que mudam rotas ou schemas terminam com `just gen-client` e deixam o frontend compilando (tipos e testes). **Nenhum teste chama o Gemini nem o Cloud TTS.** Nenhum texto do usuário nos logs.

### 7.1 Sessões de desenvolvimento

A F-08 vai num único PR (`feat/F-08-exercise-ladder`). Cada sessão roda numa conversa nova (ou num agente novo do workflow) com a skill `feature-development` e termina num ponto estável com commit. No máximo uma tarefa Alta por sessão, agrupada com as tarefas Baixa/Média coesas (mesma camada ou que a consomem).

| Sessão | Tarefas | Entrega | Leitura inicial | Modo |
|---|---|---|---|---|
| 1 | T-001, T-002 | Degrau, escolha do exercício, opções, notas sugeridas, correção da lacuna, dica e segmentos; schemas e validação das respostas da IA (domínio puro) | §1.2, §2.1, §2.7, §6.1–§6.4, §6.6, §7 (T-001, T-002); `domain/{review,terms,languages,enrichment_schema,llm_schema,enrichment}.py`, `tests/unit/test_review_domain.py`, `tests/unit/test_enrichment_schema.py` | autônoma |
| 2 | T-003, T-004 | Migração `0010`, modelos, revisão do enriquecimento, configuração; prompts do material | §2.2–§2.6, §2.8, §3.2 (modelos, revisão, config), §6.9, §7 (T-003, T-004); `adapters/db/models/{term,review_log,audio_clip,provider_call_log}.py`, `migrations/versions/0009_language_payload.py`, `application/enrichment/{process,edit}.py`, `application/terms/update_term.py`, `core/{config,container}.py`, `api/deps.py`, `tests/factories.py`, `tests/integration/test_migrations.py`, `application/practice/prompt.py`, `application/practice/prompts/*` | autônoma |
| 3 | T-005 | Reconciliação do material (inclui o áudio das frases de lacuna) | §5.2, §6.7 (reconciliação), §6.8, §7 (T-005); `application/audio/reconcile.py`, `application/review/session.py` (`load_card_content`), `tests/integration/test_audio_reconcile.py` | autônoma |
| 4 | T-006 | Geração do material no worker (reserva, chamada, validação, gravação, laço) | §5.2, §5.4, §6.7 (reserva, geração, gravação, laço), §7 (T-006); `application/enrichment/process.py`, `application/enrichment/budget.py`, `workers/{loop,__main__,enrichment}.py`, `tests/fakes/llm.py`, `tests/integration/test_enrichment_process.py`, `test_enrichment_worker.py` | autônoma |
| 5 | T-007 | Exercício na sessão de revisão (`gen-client`) | §4.1, §5.3, §6.1, §6.2, §6.10, §7 (T-007); `application/review/{session,dto}.py`, `api/v1/{review,schemas/review}.py`, `tests/api/test_review_session.py`, `test_review_audio.py`, `features/review/{ReviewSession,CardFront,CardBack,session-query,test-data}.ts*` | autônoma |
| 6 | T-008, T-009 | `reveal` e `hint`; nota e desfazer com o exercício (`gen-client`) | §4.2–§4.6, §5.2, §5.4, §6.3–§6.5, §6.10, §7 (T-008, T-009); `application/exercises/view.py`, `application/review/{session,cards,errors,grade,undo}.py`, `api/v1/{review,errors}.py`, `api/v1/schemas/review.py`, `tests/api/test_isolation.py`, `tests/api/test_review_grade.py` | autônoma |
| 7 | T-010, T-011 | Frontend: fluxo do cartão, nota sugerida, troca, múltipla escolha, escuta e autoplay por exercício | §2.9, §3.3, §6.11, §7 (T-010, T-011); `features/review/*`, `features/audio/*`, `src/test/handlers.ts` | autônoma |
| 8 | T-012 | Frontend: lacuna (campos, dica, resultado, teclado) | §2.9, §3.3, §6.4, §6.11 (lacuna), §7 (T-012); `features/review/*`, `lib/ime.ts`, `features/practice/AttemptForm.tsx` (exemplo de formulário com IME) | autônoma |
| 9 | T-013 | Prompts avaliados com amostras reais (inglês e coreano) | §6.6, §6.9, §7 (T-013); `application/exercises/prompts/*` | manual |
| 10 | T-014 | Documentação, ADRs e abertura do PR | §1.2, §3.4, §9, §10, §7 (T-014); `docs/`, `AGENTS.md`, `deploy/README.md` | manual |
| — | T-015 | Backlog, deploy e validação em produção | Após o merge | operacional |

**Execução autônoma** das sessões 1 a 8 (o blueprint precisa estar commitado antes). Pelo limite de uso, em dois lotes:
```
/blueprint-sessions docs/exercise-ladder/blueprint-exercise-ladder.md 1 2 3 4
/blueprint-sessions docs/exercise-ladder/blueprint-exercise-ladder.md 5 6 7 8
```
(acrescente `--fix-medium` para corrigir também os achados médios da revisão; `--opus` volta o implementador para o Opus). As checagens manuais abaixo viram pendências no relatório do workflow.

**Abertura manual** (trocando número e tarefas):
> Implemente a sessão *N* do blueprint `docs/exercise-ladder/blueprint-exercise-ladder.md` (T-xxx) com a skill feature-development.

**Encerramento de toda sessão:** `just lint`, `just typecheck` e `just test` verdes (`just gen-client` nas sessões 5 e 6); commit (no workflow, feito pelo agente de commit; na sessão manual, apresentado ao usuário e feito só após aprovação); desvios registrados no corpo do commit e numa nota "Ajuste na implementação" na tarefa correspondente deste blueprint; memória `exercise-ladder` atualizada pelo agente principal ao fim.

**Checagens manuais (pendências):**
- **Sessão 2**: `just migrate` no banco local com os dados atuais: revisão continua funcionando (só reconhecimento, ainda sem material); a migração também desce e sobe de novo sem erro (o usuário roda o downgrade).
- **Sessão 4**: com a chave local do Gemini e o worker rodando (`just dev`), cartões novos ganham distratores e, forçando a estabilidade de um cartão para ≥ 21 d no banco local, ele ganha frase de lacuna e o áudio dela; o gasto aparece em `provider_call_logs`.
- **Sessões 7 e 8**: no navegador, com material gerado localmente: MC (acerto e erro em cartão novo e em revisão), troca, escuta (com autoplay ligado e desligado), lacuna (exata, outra forma, digitação, dica, em branco), Enter na sugerida, desfazer reapresentando a mesma frase e as mesmas opções; aba de rede sem a resposta antes de responder.
- **Sessão 8**: no Chrome do desktop com teclado coreano e no celular Android (PWA, pela rede local com HTTPS ou depois do deploy): lacuna de 2 partes passando de um campo ao outro pelo teclado (critério 12).

**Tarefas operacionais (fora das sessões):**
- **Antes do merge (T-015)**: contar os cartões de produção por degrau para estimar o backlog inicial e o custo (§9).
- **Depois do deploy (T-015)**: acompanhar o backlog do worker; validar os critérios em produção, inclusive no Android.

### 7.2 Fase A — Domínio

#### T-001 — Degrau, exercício, opções, notas sugeridas e correção da lacuna

- **O que**: `ExerciseType` com 4 valores (`domain/review.py`); `domain/exercises.py` com tudo da §2.1 e das §6.1 a §6.4: `ExerciseConfig`, `Availability`, `GapResult`, `MaterialStatus`, `GapCheck`, `Segment`, constantes, `tier`, `desired_exercise`, `choose_exercise`, `in_steps`, `correct_option`, `shuffled_options`, `suggest_choice`, `normalize_answer`, `typo_units`, `osa_distance`, `check_gap`, `hint_mask`, `gap_segments`, `expected_display`. `back_layout` ganha o parâmetro opcional `highlight_sense` (§3.2) sem mudar o comportamento atual.
- **Onde**: `backend/app/domain/{review,exercises}.py`; `backend/tests/unit/test_exercises_domain.py`, `test_review_domain.py` (acréscimo do `back_layout`).
- **Dependências**: —
- **Critério de aceite**: RN-001 a RN-004, RN-007, RN-008, RN-014 (correção), RF-010 (máscara), RF-009 (segmentos).
- **Testes** (unitários):
  - `tier`: `reps=0` → 1; `stability` 6,9 → 1; 7 → 2; 20,9 → 2; 21 → 3; limiares de configuração diferentes (3/10) reclassificam; `leech`/`mastered` irrelevantes.
  - `desired_exercise`/`choose_exercise`: degrau 2 sem log → escuta; após escuta → reconhecimento; após reconhecimento → escuta; após MC (cartão que subiu) → escuta; sem disponibilidade → reconhecimento para cada tipo.
  - `correct_option`: sentido em destaque; sem destaque → sentido 0.
  - `shuffled_options`: mesma semente → mesma ordem; semente diferente → ordem pode mudar; índice certo aponta a tradução certa; 4 opções.
  - `suggest_choice`: errou → Again; acertou em passo → Good; em revisão → Hard.
  - `check_gap` (tabela da RN-008): exata → Good; exata com dica → Hard; outra forma (*give … up*, *giving … up*) → Hard; *gave … uo* → Hard (`close_typo`); *quit* → Again; em branco → Again; maiúsculas, espaços extras e pontuação ignorados; aspas tipográficas; em passo, Hard → Good (forma, digitação e dica); esperado com 3 letras (*ran*) e resposta *rna* → Again; transposição (*gaev*) → digitação; duas edições → Again.
  - Coreano: 포기했어요 exata → Good; 포기하다 (forma de dicionário em `others`) → `close_form`; 포기햇어요 (ㅆ→ㅅ) → `close_typo`; 포기먹어요 → Again; sílaba única esperada (갈) com erro → Again; `pogihaesseoyo` → Again; `안들어요` vale `안 들어요`; NFC (jamo soltos = sílaba pronta).
  - `hint_mask`: `gave` → `g___`; `up` → `u_`; `포기했어요` → `포____`; parte com espaço mantém o espaço.
  - `gap_segments`/`expected_display`: 1, 2 e 3 partes; parte no início e no fim da frase.
- **Complexidade**: Alta.
- **Ajuste na implementação**: `hint_mask("안 들어요")` devolve `안 ___` (primeira sílaba visível e um `_` por sílaba restante, 3), e não `안 __` como no exemplo da §6.4, que contradizia a própria regra. Um teste a mais: duas edições (`gaex`) → `wrong`.

#### T-002 — Schemas e validação das respostas da IA

- **O que**: `domain/exercise_schema.py` (§2.7, §6.6): `DistractorsOut`, `GapSentenceOut`, `ExerciseValidationError(message)`, `distractors_json_schema()`, `gap_sentence_json_schema()` (via `simplify_json_schema`), `validate_distractors(raw, *, term_text, translations)`, `validate_gap_sentence(raw, *, language, term_text, canonical_form, existing_sentences) -> ValidatedGapSentence(text, parts: tuple[tuple[int,int],...], other_forms, translation_pt, translation_highlight)`.
- **Onde**: `backend/app/domain/exercise_schema.py`; `backend/tests/unit/test_exercise_schema.py`.
- **Dependências**: T-001 (`normalize_answer`).
- **Critério de aceite**: RN-005, RN-006 (estrutura), RN-013.
- **Testes** (unitários): distratores válidos; 2 ou 4 itens → erro; repetidos (casefold) → erro; igual a uma tradução → erro; igual a um pedaço de tradução com vírgula (`"ciúme, inveja"` → `"inveja"`) → erro; igual ao termo → erro; JSON inválido → erro. Lacuna: 1 parte; 2 partes separadas (*Don't give it up now* com `give`/`up`); 3 partes; parte não encontrada → erro; parte fora de ordem → erro; parte dentro de outra palavra no inglês (*up* em *cup*) → não conta; coreano por substring (`포기했어요` em `포기했어요.`); parte = frase inteira → erro; `translation_term` ausente da tradução → erro; `dictionary_form` diferente do termo → erro; frase igual a uma existente → erro; 4 partes → erro; campo extra → erro; schemas sem `$ref`.
- **Complexidade**: Média.

### 7.3 Fase B — Persistência

#### T-003 — Migração `0010_exercise_ladder`, modelos, revisão e configuração

- **O que**: migração (compatível com a versão anterior: colunas novas com padrão ou nulas, tabelas novas, `CHECK` recriados) com `terms.enrichment_revision`, `term_distractors`, `gap_sentences`, colunas de `review_logs`, `CHECK` de `exercise_type`, `suggested_rating` e `operation`; `downgrade` reverte tudo. Modelos `TermDistractors` e `GapSentence` (`adapters/db/models/exercise_material.py`) e campos novos em `Term` e `ReviewLog`; `ProviderOperation` com as 4 operações. `enrichment_revision += 1` em `apply_result` (os dois ramos), `edit_enrichment` e `_on_text_edited`. `EXERCISE_TIER2_DAYS`/`EXERCISE_TIER3_DAYS` (§2.8) com validação, `get_exercise_config`, `ExerciseConfigDep`; `.env.example`. Fábricas: `make_term_distractors`, `make_gap_sentence`, e um jeito de criar cartão num degrau (`stability`, `reps`, `phase`).
- **Onde**: `backend/migrations/versions/0010_exercise_ladder.py`; `backend/app/adapters/db/models/{exercise_material,term,review_log,__init__}.py`; `backend/app/domain/enrichment.py`; `backend/app/application/enrichment/{process,edit}.py`; `backend/app/application/terms/update_term.py`; `backend/app/core/{config,container}.py`; `backend/app/api/deps.py`; `.env.example`; `backend/tests/factories.py`; testes.
- **Dependências**: T-001.
- **Critério de aceite**: §2.2–§2.6, §2.8; RN-011 (revisão sobe nos três casos).
- **Testes**: integração — `test_migrations` (upgrade/downgrade/upgrade); `CHECK` recusa `exercise_type`/`status`/`operation` inválidos; cascata: excluir termo apaga distratores e frases; excluir frase deixa `review_logs.gap_sentence_id` nulo; revisão sobe ao processar (reconhecido e não reconhecido), ao editar o enriquecimento e ao editar o texto (testes nos arquivos existentes de processamento e de edição). Unitário — configuração: `7/21` ok; `21/7`, `0/21` e iguais → erro no boot.
- **Complexidade**: Média.
- **Ajuste na implementação**: o `downgrade` apaga as chamadas das 4 operações novas e regrava `review_logs.exercise_type` como `recognition` antes de restaurar os `CHECK` antigos. Fábrica de degrau: `make_card_in_tier(db, term, tier, config)`. Worker: `get_exercise_config` existe, mas só é ligado ao worker na sessão 4 (T-006).

### 7.4 Fase C — Geração do material

#### T-004 — Prompts dos distratores e da frase de lacuna

- **O que**: `application/exercises/prompts/distractors_v1{,.en,.ko}.md` e `gap_sentence_v1{,.en,.ko}.md` (§6.9); `application/exercises/prompt.py`: `DistractorsPrompt`/`GapPrompt` (system, user, e os dados de validação: `term_text`, `canonical_form`, `translations`, `existing_sentences`, `sense_index`), `build_distractors_prompt(...)`, `build_gap_prompt(...)`, `prompt_version(kind, language)`, `repair_instruction`, e a função que escolhe o sentido-alvo (próxima frente do rodízio, §6.9).
- **Onde**: `backend/app/application/exercises/{__init__,prompt}.py`, `prompts/*`; `backend/tests/unit/test_exercise_prompt.py`.
- **Dependências**: T-002 (recebe dados simples; não usa os modelos da T-003).
- **Critério de aceite**: RN-005, RN-006, RN-014 (instruções do coreano), D7 (frases anteriores no prompt).
- **Testes** (unitários): prompt dos distratores lista todos os sentidos e traduções; prompt da lacuna traz nível, interesses, sentido-alvo, frases a evitar e as últimas 5 frases de lacuna com as partes; sentido-alvo = sentido da próxima frente do rodízio; sem sentido → 0; seção do idioma certa (`.ko.md` no coreano); `prompt_version` por idioma.
- **Complexidade**: Média.
- **Ajuste na implementação**: a linha `Target sense:` do prompt da lacuna não leva número (como no exemplo do §6.9); `build_gap_prompt` recebe `canonical_form`, `avoid_sentences` e `previous` (da mais antiga à mais recente, corta nas últimas 5), e `existing_sentences` = evitar + anteriores.

#### T-005 — Reconciliação do material e áudio das frases de lacuna

- **O que**: `application/exercises/reconcile.py: reconcile_material(db, config, now)` (§6.7, reconciliação); `application/audio/reconcile._desired_texts` com as frases de lacuna (§6.8).
- **Onde**: `backend/app/application/exercises/reconcile.py`; `backend/app/application/audio/reconcile.py`; `backend/tests/integration/test_material_reconcile.py`, `test_audio_reconcile.py` (acréscimos).
- **Dependências**: T-003.
- **Critério de aceite**: RF-015, RF-016 (gatilhos: termo pronto, descida, backlog, frase usada), RN-009, RN-010, RN-011, D4, D7.
- **Testes** (integração): cartão novo → distratores `pending`; cartão no degrau 2 → nada; suspenso → nada; termo `unrecognized`/sem enriquecimento → nada; cartão que desce ao degrau 1 sem distratores → `pending`; distratores `ready` vigentes de cartão no degrau 3 → mantidos; revisão do termo sobe → distratores reabertos como `pending` (se desejados) ou apagados (se não); `pending` de cartão que saiu do degrau → apagado; `generating` nunca é apagado; `failed` de ontem → `pending`; `failed` de hoje → continua. Lacuna: cartão no degrau 3 sem frase → `pending`; com uma não usada (qualquer status) → nada; com só usadas → `pending`; duas não usadas (após desfazer) → nada; não usada de revisão antiga → apagada e nova `pending`; cartão que sai do degrau 3 mantém a `ready`; idempotência (duas execuções = mesmo estado). Áudio: frase `ready` não usada entra no desejado; a última usada do cartão também; usadas anteriores saem; `pending` não entra.
- **Complexidade**: Alta.

#### T-006 — Geração do material no worker

- **O que**: `application/exercises/process.py` (§6.7: `claim_next_material`, `run_material`, `store_distractors`, `store_gap_sentence`, `_log_call` com as operações novas, `process_next_material`, `reset_interrupted_material`); `workers/loop.py` com a ordem da §6.7, a reconciliação do material junto da do áudio e o reset na partida; `workers/__main__.py` passando `ExerciseConfig`. Fake do LLM com respostas por operação (se ainda não suportar).
- **Onde**: `backend/app/application/exercises/process.py`; `backend/app/workers/{loop,__main__}.py`; `backend/tests/fakes/llm.py`; `backend/tests/integration/test_material_process.py`, `test_enrichment_worker.py` (acréscimos do laço).
- **Dependências**: T-004, T-005.
- **Critério de aceite**: RF-015, RF-016, RN-012 (prioridade, limite, registro), RN-013 (validação e reparo), §5.2 e §5.4 (guardas).
- **Testes** (integração, com o fake do LLM): reserva o pendente do cartão que vence primeiro entre as duas tabelas; usuário com limite atingido é pulado; limite atingido no meio → volta a `pending`; distratores válidos → `ready` com `options`, `model`, `prompt_version`; frase válida → `ready` com posições calculadas, `sense_index` e `translation_highlight`; inválida e reparada → `ready` com 2 chamadas registradas (`*_repair`); inválida duas vezes → `failed`; 3 transitórias → `failed`; erro de configuração → `failed`; revisão do termo mudou durante a chamada → resultado descartado, linha `pending`; linha apagada durante a chamada → descartado sem erro; chamadas em `provider_call_logs` com `term_id` e operação certos; `reset_interrupted_material`; laço: enriquecimento pendente é processado antes do material, e material antes do áudio.
- **Complexidade**: Alta.

> **Ajuste na implementação (sessão 4)**: `run_worker` recebe `exercise_config` como argumento nomeado opcional (padrão `ExerciseConfig()`), ligado em `__main__` por `get_exercise_config`. O fake do LLM não mudou: o roteiro por ordem basta, porque o laço processa uma operação por vez. A reserva só pega linha com `enrichment_revision` igual à do termo (linha com revisão antiga espera a reconciliação) e incrementa `attempts`. Reconciliação do material e do áudio rodam em sessões separadas no laço.

### 7.5 Fase D — Revisão na API

#### T-007 — Exercício na sessão de revisão

- **O que**: `application/exercises/view.py` (`current_exercise`, §6.1, §6.2, §6.10); `build_card_view` devolve a união da §4.1 (`dto.py`: `RecognitionExerciseView`, `MultipleChoiceExerciseView`, `ListeningExerciseView`, `GapExerciseView`); `card_parts(...)` extraído para reuso; `get_session`/`grade_card`/`undo_review` recebem `exercise_config`; `_upcoming_audio` pelo exercício do próximo cartão; schemas Pydantic com `type: Literal[...]` e `Field(discriminator="type")`; `ExerciseConfigDep` nas rotas. `just gen-client`. Frontend mínimo para compilar: `ReviewSession` lê `card.exercise`; reconhecimento funciona como hoje; os outros tipos mostram provisoriamente o botão "Trocar para reconhecimento" desabilitado e um aviso (substituídos nas sessões 7 e 8; nada é publicado antes do PR).
- **Onde**: `backend/app/application/exercises/view.py`; `backend/app/application/review/{session,dto,grade,undo}.py`; `backend/app/api/v1/{review,schemas/review}.py`; `frontend/src/api/schema.d.ts` (gerado); `frontend/src/features/review/{ReviewSession,CardFront,CardBack,session-query,test-data}.ts*`; `backend/tests/api/test_review_session.py`, `test_review_audio.py`.
- **Dependências**: T-003 (T-006 não é necessária: os testes criam o material com as fábricas).
- **Critério de aceite**: RF-001, RF-002, RF-005 (frente), RF-007 (frente), RF-009 (frente), RN-001 a RN-004, critérios 1 e 9; resposta ausente do payload (D5).
- **Testes** (api): cartão novo com distratores → `multiple_choice` com 4 opções contendo a tradução do sentido em destaque e os 3 distratores, **sem** `correct_index`, `back` ou `term` fora do lugar; sem distratores → `recognition`; distratores de revisão antiga → `recognition`; degrau 2 sem log → `listening` só com `front_audio` (sem texto); depois de um log de escuta → `recognition`; frente sem áudio pronto → `recognition`; degrau 3 com frase pronta e áudio pronto → `gap` com segmentos e tradução, sem termo, verso e áudio; frase sem áudio → `recognition`; duas não usadas → a mais antiga; mudar o limiar na configuração do teste muda o tipo; opções na mesma ordem em duas leituras; `upcoming_audio` do próximo cartão de lacuna vazio. Frontend: testes atuais da revisão verdes com o reconhecimento.
- **Complexidade**: Alta.

> **Ajuste na implementação (sessão 5)**: `current_exercise` recebe os dados já carregados (termo, sentidos, sentido em destaque, texto da frente, semente) em vez de importar `session.py`, para evitar import circular; `card_parts` (conteúdo, sentidos, layout) fica em `session.py`. Os DTOs ganham `type` literal para o discriminador do Pydantic funcionar com `from_attributes`. No frontend, `ReviewSession` achata o exercício de reconhecimento (`RecognitionCard`) para `CardFront`/`CardBack`; os demais tipos mostram só o aviso e o botão desabilitado. `grade_card`/`undo_review` recebem `exercise_config` (o `grade` ainda grava `recognition`, até a sessão 6). Os testes existentes leem `card.exercise`; os novos estão em `tests/api/test_review_exercise.py`.

#### T-008 — `reveal` e `hint`

- **O que**: `application/exercises/reveal.py` (`reveal_exercise`, `gap_hint`; §4.2, §4.3, §6.10); `application/exercises/errors.py`; rotas `POST /cards/{card_id}/exercise/reveal` e `/hint` com corpo discriminado por `kind`; `exercise_stale` em `api/v1/errors.py`. `just gen-client`. Suíte de isolamento com os dois endpoints.
- **Onde**: `backend/app/application/exercises/{reveal,errors}.py`; `backend/app/api/v1/{review,errors}.py`, `schemas/review.py`; `frontend/src/api/schema.d.ts`; `backend/tests/api/test_exercise_reveal.py`, `test_isolation.py`.
- **Dependências**: T-007.
- **Critério de aceite**: RF-003, RF-006, RF-008, RF-010, RF-011 (resultado e áudio), RN-007, RN-008, RN-014, RN-016; critérios 2, 3, 5, 6, 7 (sem gasto de material: nada gravado).
- **Testes** (api): `choice` certa em cartão novo → `correct_index`, `suggested_rating = good`, verso; errada → `again`; certa em revisão → `hard`; `gap` exata → `correct`/`good` com `expected_parts`, `gap_audio` e verso destacando o sentido da frase; com dica → `hard`; outra forma → `close_form`; digitação → `close_typo`; coreano (forma de dicionário, romanização); número de partes errado → 422; parte com 101 caracteres → 422; `listening` → termo, frente e verso; `switch` de MC, escuta e lacuna → reconhecimento; `switch` com o cartão em reconhecimento → `exercise_stale`; `kind` diferente do exercício atual → `exercise_stale`; id de frase diferente → `exercise_stale`; versão antiga → `card_stale`; suspenso → `card_stale`; `hint` → máscaras; nada gravado no banco após `reveal`/`hint` (logs e `used_at` iguais); cartão de outro usuário → 404.
- **Complexidade**: Alta.

> **Ajuste na implementação (sessão 6)**: `view.py` ganhou `mc_material` (opções e índice certo), usado pela sessão, pelo `reveal` e pela nota; em `session.py`, `_exercise_for` virou `exercise_for` e a montagem do reconhecimento foi extraída para `recognition_view` (aceita um layout próprio, usado no verso da lacuna). Número de partes diferente do da frase → `ReviewInputError(invalid_gap_parts)` (422), e os códigos `invalid_gap_parts` e `exercise_stale` entraram em `ErrorInfo`. O `reveal` de `listening` só vale com o exercício atual `listening`; o `switch` vale em MC, escuta e lacuna. Testes em `test_exercise_reveal.py`; sondas de isolamento em `test_isolation.py`.

#### T-009 — Nota e desfazer com o exercício

- **O que**: `GradeRequest.exercise` (§4.4) e `grade_card` (§6.5): campos novos do log, sugerida recalculada, `used_at`; `undo_review` devolve a frase (§4.5). `just gen-client`.
- **Onde**: `backend/app/application/review/{grade,undo}.py`; `backend/app/api/v1/schemas/review.py`; `frontend/src/api/schema.d.ts`; `backend/tests/api/test_review_grade.py` (e `test_exercise_grade.py` se ficar grande).
- **Dependências**: T-008.
- **Critério de aceite**: RF-013, RF-014, RN-002 (troca conta como reconhecimento), RN-010, D6, D13; critérios 7 e 8.
- **Testes** (api): nota sem `exercise` → log `recognition`, como hoje; MC respondida → `multiple_choice`, `answer` com índice e texto, `suggested_rating`; MC trocada → `recognition`, `switched = true`, sem sugerida; escuta → `listening`; escuta trocada → `recognition` e a próxima apresentação do cartão no degrau 2 é escuta; lacuna → `gap`, `parts`, `hint_used`, `gap_sentence_id`, `front_kind` nulo, frase `used_at` preenchido; lacuna trocada → `recognition`, `switched`, frase **não** usada e reapresentada na próxima vez; nota com a nota do usuário diferente da sugerida grava a do usuário; material apagado antes da nota → nota gravada com sugerida nula; desfazer lacuna → `used_at` nulo e a sessão devolve a mesma frase, mesmo com uma frase mais nova já `ready`; desfazer MC → mesmas opções na mesma ordem; desfazer escuta → escuta de novo.
- **Complexidade**: Média.

> **Ajuste na implementação (sessão 6)**: `GradeExercise` (dataclass) vive em `grade.py`; `_evaluate` recalcula a sugerida (MC por `mc_material` com a semente do estado antes da nota; lacuna por `check_gap`) e marca `used_at` com `UPDATE ... WHERE used_at IS NULL` usando o `now` do relógio. Frase de lacuna trocada ou sem `parts` só grava `gap_sentence_id`. O desfazer zera `used_at` só se o log não foi trocado. Testes em `test_exercise_grade.py`.

### 7.6 Fase E — Frontend

#### T-010 — Fluxo do cartão, nota sugerida, troca e múltipla escolha

- **O que**: §6.11 para reconhecimento e MC: fases por cartão em `useReviewSession`, `useExerciseActions` (`reveal`), `MultipleChoiceFront` (opções em botões grandes; após a resposta, verde/vermelho e desabilitadas), `SwitchButton` (MC; escuta e lacuna o usam nas próximas sessões), `GradeButtons` com `suggested`, `useReviewHotkeys` (Enter = sugerida; espaço só no reconhecimento), `CardFront`/`CardBack` com `term`/`front`/`back`, payload `exercise` na nota, mensagens da §2.9, tratamento de `exercise_stale`/`card_stale`/`card_not_found`; prefetch por tipo.
- **Onde**: `frontend/src/features/review/**`, `frontend/src/features/audio/prefetch.ts`, `frontend/src/test/handlers.ts`.
- **Dependências**: T-009.
- **Critério de aceite**: RF-003, RF-004, RF-005, RF-006, RF-012, RF-013 (envio), critérios 2, 3, 7, 8 (MC).
- **Testes** (Vitest + MSW): MC mostra termo, frase e 4 opções; tocar a certa → verde, verso e "sugerida" no Good; errada → vermelha + certa verde + sugerida Again; Enter registra a sugerida e envia `exercise` com `choice_index`; teclas 1–4 continuam; trocar → reconhecimento e a nota envia `switched: true`; `exercise_stale` → toast e recarga; erro de rede no `reveal` → mensagem e nova tentativa; reconhecimento continua como antes (espaço revela); desfazer reapresenta a MC.
- **Ajuste na implementação (sessão 7)**: `useExerciseActions` cobre só o `reveal` (a mutação `hint` entra na T-012, onde é usada); o estado por cartão (`CardState`) é zerado após a nota e o desfazer; `CardBack` recebe `term`/`back`/`leech` e `CardFront` `term`/`front`; no cartão de lacuna (até a T-012) o botão "Trocar para reconhecimento" já funciona e a nota envia `gap_sentence_id`; o rótulo "sugerida" aparece junto do intervalo no botão; opção da MC marcada com `data-result`.
- **Complexidade**: Alta.

#### T-011 — Escuta e autoplay por exercício

- **O que**: `ListeningFront` (botão de tocar em destaque com 0,75×, "Revelar", troca); revelar chama `reveal(listening)` e mostra termo, frase e verso; `useAutoplay` com `mode` (§6.11, RN-015); `useAutoplayAfterAnswer` (usado pela lacuna na sessão seguinte); prefetch da escuta só da frase.
- **Onde**: `frontend/src/features/review/exercises/ListeningFront.tsx`, `features/review/{ReviewSession,useReviewSession,useReviewHotkeys}.ts*`, `features/audio/useAutoplay.ts` (+ testes).
- **Dependências**: T-010.
- **Critério de aceite**: RF-007, RF-008, RN-015, critério 4.
- **Testes**: escuta sem texto na frente; com `autoplay_sentence` ligado toca só a frase (não o termo); desligado, não toca; espaço e "Revelar" chamam o `reveal` e mostram termo, frase e verso, sem sugerida; trocar → reconhecimento; `useAutoplay` em cada modo; `useAutoplayAfterAnswer` toca só com `autoplay_sentence` e uma vez por cartão.
- **Ajuste na implementação (sessão 7)**: `useAutoplay` ganhou `mode` (`term_and_front` padrão, `front_only`, `none`) e `useAutoplayAfterAnswer` (uma vez por cartão, só com `autoplay_sentence`); a escuta usa `SentenceAudio` ampliado (sem variante nova de botão); depois de trocar, o autoplay não toca de novo.
- **Complexidade**: Média.

#### T-012 — Lacuna

- **O que**: `GapFront` (frase com campos inline, tradução com o trecho do termo destacado, "Dica" → `hint` com as máscaras como placeholder, "Enviar", troca) e `GapResult` (cada parte marcada certo/quase/errado, mensagem da §2.9, áudio da frase completa com `useAutoplayAfterAnswer`); comportamento do teclado da §6.11 (IME, "próximo", envio, foco).
- **Onde**: `frontend/src/features/review/exercises/{GapFront,GapResult}.tsx`, `features/review/{ReviewSession,useReviewSession,useReviewHotkeys,labels}.ts*` (+ testes).
- **Dependências**: T-011.
- **Critério de aceite**: RF-009, RF-010, RF-011, RF-012 (Enter), RN-014 (sem romanização na frente), RN-015, critérios 5, 6, 11, 12 (parte automatizável).
- **Testes**: 2 partes → 2 campos; Enter no 1º foca o 2º, no 2º envia; Enter durante composição (`isComposing`) não avança; "Dica" mostra `g___`/`u_` e a nota envia `hint_used: true`; resultado `close_form` mostra "Certo! Na frase, a forma é *gave up*"; `wrong` mostra "A resposta era …"; sem áudio antes do envio e áudio depois; Enter depois do envio registra a sugerida (foco fora dos campos); desfazer reapresenta a mesma frase; trocar mantém a frase para a próxima vez (nota com `switched`).
- **Complexidade**: Alta.
- **Ajuste na implementação (sessão 8)**: `useExerciseActions` ganhou `hint` (máscaras mostradas como `placeholder` dos campos; o uso da dica vai no `reveal` e na nota); `GapFront` guarda o texto digitado e `GapResult` marca cada parte comparando com `expected_parts` no cliente (igual = certo; diferente = "quase" se o resultado geral não for `wrong`, senão errado), pois o servidor devolve só o resultado geral; as partes enviadas ficam no estado do cartão (`gapParts`) para a nota; o `lang` dos campos vem do idioma ativo (`/languages`), já que `GapExercise` não traz o idioma; os textos da lacuna ficaram em `labels.ts` (`GAP_*`, `expectedLabel`) e o aviso provisório `NON_RECOGNITION_NOTICE` foi removido. Testes em `ReviewGap.test.tsx`.

### 7.7 Fase F — Validação, documentação e produção

#### T-013 — Prompts avaliados com amostras reais (manual)

- **O que**: com o usuário: (1) escolher ~6 termos em inglês (palavra, phrasal verb separável, expressão, adjetivo) e ~4 em coreano (verbo, adjetivo, expressão com partícula) dos dados locais; (2) gerar distratores e 3 frases de lacuna de cada um pelo próprio worker local (com a chave local), forçando o degrau no banco local; (3) montar uma página legível (frases, partes, tradução, outras formas, distratores) e revisar com o usuário (e com a usuária do coreano, se ele quiser); (4) ajustar os prompts e, se preciso, os limites de validação (§6.6) e de digitação (§6.3), com nova rodada se mudarem muito; (5) commit com aprovação. Registrar o custo médio por item.
- **Onde**: `backend/app/application/exercises/prompts/*`; nota do resultado nesta tarefa.
- **Dependências**: T-006 (idealmente o lote autônomo completo, para conferir na tela).
- **Critério de aceite**: RN-005, RN-006 (variação junta/separada em várias gerações — critério 5), RN-014; custo próximo da estimativa do FRD.
- **Testes**: os da T-004 e da T-006 continuam verdes.
- **Complexidade**: Média.
- **Resultado (2026-12-16)**: 11 termos (6 em inglês, 5 em coreano), 3 rodadas de lacuna por termo, avaliadas pelo agente a pedido do usuário. Problemas da 1ª rodada e ajustes (prompts editados na própria v1, que nunca foi para produção):
  - opção certa da MC se entregava pelo formato ("esperar, aguardar" contra opções curtas): `correct_option` passa a usar a primeira alternativa da tradução (`short_translation`); o prompt pede distratores no mesmo formato e a validação recusa distrator com vírgula ou ponto e vírgula; distratores seguem o tipo do primeiro sentido (`drink` vinha com substantivos);
  - lacuna com sinônimo no lugar do termo (`바쁘다` → `정신이 없어요`) e palavra de fora dentro da parte (`마음에 쏙 들어요`): o prompt pede só formas do termo e palavras de fora visíveis; no coreano, a validação recusa a parte com palavra cuja consoante inicial não está no termo (aceita radical irregular: 듣다 → 들어요);
  - expressão partida demais (`go | with | the`, sem `flow`): o prompt mantém juntas as palavras que estão juntas, e no inglês a validação exige a última palavra da expressão em alguma parte (exceto marcadores como `one's`);
  - coreano: frases cotidianas e coerentes, tradução fiel ao tempo verbal; destaque da tradução sem `casefold`.
  - Ficam deslizes pontuais do modelo no português da tradução (erro de digitação, "Tome seu tempo"), visíveis só depois da resposta.
  - Custo médio: distratores US$ 0,0002, frase de lacuna US$ 0,0005 (estimativa do FRD: 0,0005 e 0,0007). Nenhuma falha nas chamadas.

#### T-014 — Documentação, ADRs e PR (manual)

- **O que**: atualizar os ADRs 0014 (material como item da fila, reconciliação, ordem do laço), 0016 (exercício recalculado na sessão, `reveal`/`hint`, resposta só no servidor, nota nunca recusada pelo material) e 0015 (operações e prompts novos), `docs/adr/README.md` se preciso; `docs/project-overview.md` (q9 resolvida; F-08 implementada sem a produção escrita); `docs/delivery-plan.md`; `AGENTS.md` (descrições das linhas 0014/0016); `deploy/README.md` (variáveis da §2.8); abrir o PR com aprovação do usuário (título e corpo sem atribuição de IA).
- **Onde**: arquivos citados.
- **Dependências**: T-012, T-013.
- **Critério de aceite**: §3.4 completa.
- **Testes**: —
- **Complexidade**: Baixa.

#### T-015 — Backlog, deploy e validação em produção (operacional, com o usuário)

- **O que**: antes do merge, contar os cartões de produção por degrau (consulta de leitura com os limiares 7/21, por usuário e idioma) e estimar o backlog (degrau 1 × ~US$ 0,0005 + degrau 3 × ~US$ 0,0007) e o tempo do worker (~2–3 s por item); conferir o limite diário de custo de cada usuário para o backlog não ficar preso por dias; merge e deploy; acompanhar o worker até o backlog acabar; validar em produção os critérios 1 a 11 e o 12 no celular Android; marcar a F-08 (sem produção escrita) como concluída no plano de entregas.
- **Dependências**: T-014.
- **Critério de aceite**: critérios 1 a 12 do FRD.

### 7.8 Grafo de dependências

```
T-001 ─┬─ T-002 ─── T-004 ─┐
       └─ T-003 ─┬─ T-005 ─┴─ T-006 ─────────────── T-013 ─┐
                 └─ T-007 ── T-008 ── T-009 ── T-010 ── T-011 ── T-012 ── T-014 ── T-015
```

## 8. Matriz de Rastreabilidade

### 8.1 Requisitos → tarefas

| Requisito | Tarefas |
|---|---|
| RF-001 Exercício pelo degrau | T-001, T-007, T-010 |
| RF-002 Reconhecimento como reserva | T-001, T-007 |
| RF-003 Trocar para reconhecimento | T-008, T-009, T-010, T-011, T-012 |
| RF-004 Fim comum | T-008, T-010 |
| RF-005 Frente da MC | T-001, T-007, T-010 |
| RF-006 Responder a MC | T-008, T-010 |
| RF-007 Frente da escuta | T-007, T-011 |
| RF-008 Revelar a escuta | T-008, T-011 |
| RF-009 Frente da lacuna | T-001, T-007, T-012 |
| RF-010 Dica | T-001, T-008, T-012 |
| RF-011 Responder a lacuna | T-001, T-008, T-011, T-012 |
| RF-012 Nota sugerida | T-008, T-010, T-012 |
| RF-013 Registrar o exercício | T-003, T-009, T-010 |
| RF-014 Desfazer | T-009, T-010, T-012 |
| RF-015 Gerar distratores | T-004, T-005, T-006 |
| RF-016 Gerar frase de lacuna | T-004, T-005, T-006 |
| RN-001 Degrau pela estabilidade | T-001, T-003 (config), T-005, T-007 |
| RN-002 Alternância no degrau 2 | T-001, T-007, T-009 |
| RN-003 Quando cai para reconhecimento | T-001, T-007 |
| RN-004 Opção certa | T-001, T-007 |
| RN-005 Qualidade dos distratores | T-002, T-004, T-013 |
| RN-006 Frase de lacuna | T-002, T-004, T-013 |
| RN-007 Sugerida da MC | T-001, T-008, T-009 |
| RN-008 Correção da lacuna | T-001, T-008, T-009 |
| RN-009 Quando gerar distratores | T-005 |
| RN-010 Quando gerar frase de lacuna | T-005, T-009 |
| RN-011 Material guardado e descarte | T-003, T-005, T-006 |
| RN-012 Prioridade e custo | T-005 (áudio), T-006 |
| RN-013 Validação do material | T-002, T-006 |
| RN-014 Coreano | T-001, T-002, T-004, T-008, T-012 |
| RN-015 Autoplay por exercício | T-011, T-012 |
| RN-016 Isolamento | T-003 (`user_id`), T-008 (suíte de isolamento) |
| FRD §5.5 Configuração | T-003 |
| Critérios 1–11 | T-007 a T-012 (automatizados), T-015 (produção) |
| Critério 12 (Android) | T-012 (parte automatizável), checagem da sessão 11, T-015 |

### 8.2 Edge cases → tratamento

| Cenário (FRD §7) | Tratamento | Tarefa |
|---|---|---|
| Material ainda não gerado | `Availability` falsa → reconhecimento | T-001, T-007 |
| Limite diário de IA atingido | reserva pula o usuário; geração devolvida a `pending`; reconhecimento | T-006, T-007 |
| Trava mensal do TTS | frase sem áudio pronto não é apresentada | T-007 (§6.1) |
| Termo sem nenhuma frase | MC com só o termo (`front` nulo); escuta indisponível → reconhecimento | T-007 |
| Frase da frente sem sentido | `correct_option` usa o sentido 0 | T-001 |
| Enriquecimento reprocessado ou editado | revisão sobe; material vira inválido, é reaberto ou apagado e gerado de novo | T-003, T-005 |
| Lacuna em branco | `WRONG`, Again, "A resposta era …" | T-001, T-012 |
| Romanização no coreano | `WRONG` | T-001, T-008 |
| Outro termo que serviria na frase | `WRONG`; tradução em destaque indica o esperado | T-001, T-012 |
| Sem fone / sem querer digitar | trocar para reconhecimento | T-008 a T-012 |
| Navegador bloqueou o autoplay da escuta | botão de tocar visível em destaque | T-011 |
| Cartão revisado em duas abas | `card_stale` no `reveal`, no `hint` e na nota | T-008, T-009 |
| Termo excluído ou fundido | cascata (`term_id`, `card_id`); `reveal` → 404 | T-003, T-008 |
| Cartão suspenso | reconciliação não gera; material guardado fica; `reveal` → `card_stale` | T-005, T-008 |
| (blueprint) Material muda entre `reveal` e nota | nota gravada, sugerida nula (D13) | T-009 |
| (blueprint) Worker reinicia no meio | `reset_interrupted_material` | T-006 |

### 8.3 Autovalidação

- **Rastreabilidade**: todos os RF-001 a RF-016 e RN-001 a RN-016 têm tarefa; a configuração (§5.5) está na T-003.
- **Dados de entrada (FRD §5)**: opção, partes (≤ 100), dica, nota → §4.2/§4.4; distratores (§5.2) → `term_distractors` (`options`, `enrichment_revision`, `ready_at`); frase (§5.3) → `gap_sentences` (frase, partes, respostas aceitas = partes + `other_forms` + formas do enriquecimento, tradução, sentido, áudio via reconciliação, revisão, `ready_at`/`used_at`); revisão (§5.4) → `review_logs` (§2.5); configuração (§5.5) → §2.8.
- **Estados (FRD §6)**: degrau derivado (§5.1); apresentação (§5.3); frase de lacuna: inexistente/gerando/pronta/usada/descartada → `pending`/`generating`/`ready`/`used_at`/apagada (§5.2, §6.7); "falha continua pendente" → no blueprint vira `failed` com retentativa no dia seguinte (D4), mesma consequência para o usuário (reconhecimento até ficar pronta).
- **Ajustes do FRD 1.1** cobertos: escuta respeita o autoplay (T-011), desfazer mantém a frase seguinte (T-005, T-009).
- **Dependências**: sem ciclos; T-007 não depende da geração (fábricas), o que permite paralelizar mentalmente, mas a ordem das sessões é linear.
- **Testes**: toda tarefa com lógica tem testes nos níveis aplicáveis; T-014/T-015 são documentação e operação.
- **Sessões**: toda tarefa não operacional está em exatamente uma sessão; nenhuma sessão depende de uma posterior; no máximo uma Alta por sessão; sessões 1, 6 e 7 juntam uma Alta com uma Média coesa, a 2 junta duas Médias; T-005 e T-006, e T-007 e T-008 (pares de Altas) ficam separadas.
- **Esquecidas, conferidas**: migração e downgrade (T-003), `.env.example` e `deploy/README.md` (T-003, T-014), `gen-client` (T-007 a T-009), fakes e fábricas (T-003, T-006), ADRs e overview (T-014), suíte de isolamento (T-008), estimativa do backlog (T-015).

## 9. Riscos e Pontos de Atenção

- **Backlog no deploy**: todo cartão novo está no degrau 1, então o primeiro dia gera distratores para todos os novos (mais as frases dos cartões já ≥ 21 d). Com ~2–3 s por item, centenas de itens seguram a fila de áudio por alguns minutos (o material vem antes do áudio, RN-012). Custo estimado na T-015 antes do merge; se o limite diário de algum usuário for baixo, o backlog se espalha por dias (sem efeito ruim: reconhecimento até lá).
- **Qualidade da IA**: distratores óbvios (formato diferente da certa) ou frases que escondem algo que não é o termo. Mitigação: validação objetiva (§6.6), `dictionary_form`, revisão com amostras na T-013 antes do PR.
- **Coreano**: separar o termo das partículas e o espaçamento são as partes mais frágeis. A correção ignora espaços no coreano; a validação aceita substring; a T-013 inclui o coreano.
- **Latência**: a sessão ganha algumas consultas por cartão (último log, distratores, frase, áudio) e a resposta ganha uma ida ao servidor (`reveal`). Meta da E3 (< 300 ms no servidor) continua, medida pelo `review_graded`; se piorar, juntar as consultas do material numa só.
- **Limiares**: 7/21 d vêm de uma simulação (FRD §9). Com o registro do exercício (RF-013), dá para recalibrar depois só mudando as variáveis.
- **`hint_used` vem do cliente**: o servidor não registra o pedido da dica (sem estado). Aceitável: o efeito é só na nota sugerida do próprio usuário.
- **Reconciliação a cada 5 s**: consultas por todos os cartões elegíveis. Com milhares de cartões continua leve (índices por `card_id`, `term_id`); se pesar, espaçar a reconciliação do material.

## 10. Fora do Escopo Técnico

- Produção escrita de um termo na revisão; treino livre na aba "Praticar" (I-08); nota Easy por rapidez; limiares pela interface; preferência por tipo de exercício; mostrar o degrau na lista ou no detalhe; cartão de pronúncia (F-09); reforço de `leech` pela IA (F-04); repaginação de layout (FRD §8).
- Teclas 1–4 para escolher opção na MC antes de responder (as teclas continuam sendo as notas depois da resposta).
- Botão "tentar de novo" para material `failed` (a retentativa diária cobre).
- Métricas e telas sobre o histórico de exercícios (os dados ficam gravados para isso).
