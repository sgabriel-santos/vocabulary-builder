# Blueprint Técnico — Repaginação do app (Nexo) e progresso inicial (F-12)

> Implementa o [FRD da repaginação](frd-redesign.md) (versão 1.1). Dois PRs: a **base** (backend) na branch `feat/redesign` e as **telas** (frontend) na branch `feat/F-12-redesign`, criada a partir da `main` depois do merge do primeiro.
> **Versão 1.0 (2026-12-22).** Código verificado em `8496ec9` (backend e frontend iguais aos da `main` em `f9d8f4e`).

## 1. Contexto

### 1.1 O que a entrega resolve

O app funciona, mas não tem identidade, usa mal o espaço e não dá motivo para voltar no dia seguinte. A entrega aplica a marca **Nexo** a todas as telas, troca a navegação, trata estados vazios e erros e mostra o progresso: ofensiva, meta do dia, contagens por estado e % de acertos.

### 1.2 Decisões

As decisões com **(usuário)** foram confirmadas em 2026-12-22, na escrita deste blueprint.

| # | Decisão | Motivo |
|---|---|---|
| D1 | **Dois PRs (usuário).** PR 1 com o backend, compatível com a interface atual; PR 2 com toda a interface. | O PR 1 começa logo a guardar os dias estudados, e o app nunca fica metade antigo, metade novo. Alternativas no §1.6. |
| D2 | **Dias gravados numa tabela própria**, `study_days(user_id, day, activity_count)`, sem ligação com cartões nem rodadas. | `review_logs` é apagado em cascata com o cartão, e `practice_attempts`, com a rodada. |
| D3 | **Contador de atividades** no dia: nota e frase avaliada somam 1; desfazer a nota subtrai 1; com zero, a linha é apagada. Excluir termo ou rodada não mexe no contador. | Só com um booleano não daria para saber se a nota desfeita era a única: os outros registros do dia podem já ter sido apagados (RN-004). |
| D4 | Ofensiva, recorde e situação são **calculados na leitura** a partir dos dias. | Mesmo princípio do ADR 0016. São poucas centenas de linhas por ano. Ao desfazer, o recorde volta sozinho (FRD §6.1). |
| D5 | **`review_logs.beyond_goal`** marca, ao gravar, a nota de cartão que só apareceu por causa de "Continuar revisando". | Depois da nota não há como distinguir um cartão extra de um cartão da meta. |
| D6 | **Novos ficam fora da meta depois dos extras (usuário).** Se houve extra hoje, a sessão normal não oferece mais novos; em "Continuar revisando" eles seguem aparecendo, como extras. | Sem isso, zerar as vencidas liberaria os novos do dia e reabriria a meta cumprida (critério 7). Ajusta a RN-009 da E3. |
| D7 | A meta vem pronta do servidor em `summary.goal`. `summary.total` continua existindo e **não** deve ser somado a `done_*`. | `total` inclui cartões que já receberam nota e ainda voltam; `total` também omite passos de minutos enquanto há outros cartões. |
| D8 | Progresso da conta em `GET /progress`; meta e acertos do idioma, no resumo da sessão; contagens do idioma em `GET /terms/counts`. | O escopo (conta × idioma ativo, RN-003) fica explícito no contrato, e uma falha num bloco não derruba os outros. |
| D9 | **"Suspensos" e "Fusão pendente" viram filtros condicionais (usuário)**, no fim da fila, só quando houver termos. | O RF-015 original os removia sem querer; sem eles não há como achar um termo suspenso. |
| D10 | Texto em **IBM Plex Sans** (latim) + **IBM Plex Sans KR** (Hangul) **(usuário)**; títulos em Space Grotesk. | Medido nos arquivos do `@fontsource` 5.3.1: a versão KR não tem nenhuma letra acentuada do português. |
| D11 | O layout muda em **1024 px** (`lg`). O painel lateral de Termos só aparece a partir de **1280 px** (`xl`). | Com menu de 248 px, sobram 776 px em 1024: cabe a tabela, não a tabela e o painel. |
| D12 | A **estrutura** (barra × menu, tabela × lista, prévia automática) é escolhida por um hook (`useIsDesktop`), não por CSS. Espaçamento e colunas simples usam `lg:`. | Esconder por CSS deixaria links duplicados no DOM (leitor de tela e testes veriam dois "Praticar"). |
| D13 | O modo foco é da **rota `/review`**: o `AppShell` não desenha a navegação ali, e a própria tela se envolve na navegação nos estados vazios. | Evita a navegação piscar enquanto a sessão carrega. |
| D14 | O manifesto **não** ganha `id`; `start_url` e o caminho do manifesto não mudam. | Sem `id`, o Chrome deriva a identidade do `start_url`. Um `id` diferente do calculado faria o Android tratar o app como outro. |
| D15 | Os recortes de Hangul ficam **fora do precache** do service worker. | O `globPatterns` atual inclui `woff2`: baixaria 92 arquivos por peso (~1,1 MB cada peso) em toda instalação e atualização. |

### 1.3 Arquitetura relevante (código atual)

- **Sessão** (`application/review/session.py`): sem estado. `_candidates` + `day_counters` + `plan_session` (domínio puro) a cada `GET`, nota e desfazer. A nota (`grade.py`) e o desfazer (`undo.py`) fazem `commit` e depois recalculam a sessão. `languages/overview.py` usa as mesmas funções para o `due_count` de cada idioma.
- **Dia**: `business_date(now)` (`domain/review.py`) e `day_start_utc(now)` (`domain/enrichment.py`), em `America/Sao_Paulo`.
- **Prática** (`application/practice/submit.py`): a tentativa é gravada numa segunda sessão de banco, depois da IA; se a rodada sumiu, há `rollback` e `PracticeRoundNotFound`.
- **Lista** (`application/terms/list_terms.py`): `_STATUS_FILTERS`, `_mastery_filter` (exclui suspensos) e `mastery_sql`. A tradução principal é `payload["senses"][0]["translation_pt"]`.
- **Frontend**: `AppShell` envolve todas as rotas de `_authenticated.tsx`; `/` é o `ReviewHome`; `/review` é a sessão. As chaves do openapi-react-query são `["get", "<rota>", params]`: invalidar `["get", "/api/v1/terms"]` **não** atinge `/api/v1/terms/counts`.
- **Deploy**: o `migrate` roda antes da `api`; na troca de containers há alguns segundos em que a API antiga ainda pode gravar (§9, R1).

### 1.4 Stack e convenções

Python 3.14, FastAPI, SQLAlchemy 2.0 async, psycopg 3, Alembic, Pydantic v2; React + TypeScript strict, TanStack Router/Query, openapi-fetch, Tailwind v4, shadcn (estilo `base-nova`, sobre `@base-ui/react`), Vitest + Testing Library + MSW; pytest com testcontainers. Código e commits em inglês; documentação e interface em pt-BR. JSON em `snake_case`. `just gen-client` depois de mudar rotas ou schemas. Comentários só para o *porquê* não óbvio. Nenhum teste chama Gemini nem Cloud TTS. Nenhum texto do usuário nos logs. Horário sempre pelo port `Clock`.

### 1.5 Requisitos do FRD (resumo)

- **RF-001** identidade; **RF-002/003** navegação; **RF-004** foco; **RF-005** login com mostrar senha.
- **RF-006/007** Início e meta cumprida; **RF-008** cartão da ofensiva; **RF-009** calendário; **RF-010** fim da sessão.
- **RF-011** faixa inferior única, legenda das notas no "⋯"; **RF-012** atalhos visíveis no desktop; **RF-013** tradução só no verso.
- **RF-014 a 016** lista, filtros com contagem, busca pela tradução; **RF-017** detalhe com abas e menu "⋯".
- **RF-018** captura em abas; **RF-019** prévia automática no desktop; **RF-020/021** avaliação, histórico e rodada.
- **RF-022/023** configurações em blocos, barra de alterações, confirmação ao sair.
- **RF-024 a 026** vazio, carregando, erro.
- **RN-001** o que marca o dia; **RN-002** cálculo; **RN-003** conta × idioma; **RN-004** dia permanece, exceto desfazer; **RN-005** meta; **RN-006** % de acertos; **RN-007** contagens = filtros; **RN-008** recorde; **RN-009** acessibilidade.

### 1.6 Estratégia de entrega (comparação)

| | PR único | **2 PRs (escolhida)** | 4 fases |
|---|---|---|---|
| Dias protegidos contra exclusão | só no fim | **desde o PR 1** | desde a fase 1 |
| Convivência de telas antigas e novas | nenhuma | **nenhuma** | semanas |
| Risco por deploy | alto: migração e interface juntas | **médio: migração isolada; depois só frontend** | baixo |
| Voltar atrás | inclui migração | **PR 2 volta só com a imagem anterior** | por fase |
| Revisão | um diff enorme | **dois; o segundo é grande, mas só de telas** | quatro |

O PR 1 muda pouco para quem usa: a busca passa a achar traduções, e a regra D6 passa a valer.

## 2. Modelos de Dados

### 2.1 `study_days` (nova; migração `0011_study_days`)

| Coluna | Tipo | Regra | Origem |
|---|---|---|---|
| `user_id` | uuid, FK `users.id` `ON DELETE CASCADE` | PK | RN-003 |
| `day` | date | PK; dia de Brasília do instante gravado | RN-001 |
| `activity_count` | integer, not null | `CHECK (activity_count >= 1)`, nome `activity_count_positive` | RN-004 |

Sem idioma (a ofensiva é da conta) e sem índice extra: a PK `(user_id, day)` atende às consultas. Model em `adapters/db/models/study_day.py`, exportado em `models/__init__.py`.

### 2.2 `review_logs.beyond_goal` (alterada, mesma migração)

`boolean not null server_default false`. `true` quando o cartão só estava disponível por causa de "Continuar revisando" (D5).

### 2.3 Recuperação dos dias (na migração)

```sql
INSERT INTO study_days (user_id, day, activity_count)
SELECT user_id, day, count(*)
FROM (
  SELECT user_id, (reviewed_at AT TIME ZONE 'America/Sao_Paulo')::date AS day
  FROM review_logs
  UNION ALL
  SELECT r.user_id, (a.created_at AT TIME ZONE 'America/Sao_Paulo')::date
  FROM practice_attempts a JOIN practice_rounds r ON r.id = a.round_id
) AS activity
GROUP BY user_id, day
```

As colunas são `timestamptz`, então `AT TIME ZONE` devolve a hora local. O fuso é escrito literalmente: migração não importa código do app. O contador recuperado permite desfazer corretamente uma nota dada antes do deploy.

`downgrade`: apaga a tabela e a coluna. Perde os dias cujos registros já foram excluídos.

### 2.4 Domínio (`domain/progress.py`, novo; puro)

```python
class StreakSituation(StrEnum):
    NEVER = "never"                  # nunca estudou
    BROKEN = "broken"                # nem hoje nem ontem
    PENDING_TODAY = "pending_today"  # ontem sim, hoje ainda não
    STUDIED_TODAY = "studied_today"
    NEW_RECORD = "new_record"        # hoje ultrapassou a maior ofensiva anterior

@dataclass(frozen=True)
class DayMark:
    date: date
    studied: bool

@dataclass(frozen=True)
class StreakSummary:
    situation: StreakSituation
    current: int
    best: int
    total_days: int
    first_day: date | None
    week: tuple[DayMark, ...]        # 7 dias desde o início da ofensiva; depois, os 7 até hoje
```

### 2.5 Domínio da meta (`domain/review.py`, ampliado)

```python
@dataclass(frozen=True)
class DayCounters:
    new_done: int = 0
    reviews_done: int = 0
    graded_ids: frozenset[uuid.UUID] = frozenset()  # cartões com nota hoje
    extra_ids: frozenset[uuid.UUID] = frozenset()   # os que têm algum log beyond_goal hoje
    answers: int = 0
    correct: int = 0                                # nota != again

@dataclass(frozen=True)
class DayGoal:
    done: int
    total: int
    remaining: int
    beyond: int       # extras ainda disponíveis em "Continuar revisando"
```

`SessionSummary` ganha `goal: DayGoal`, `answers_today: int` e `correct_today: int`. Os campos atuais ficam como estão.

### 2.6 Lista de termos

- `CardBadgeView` ganha `due_in_days: int | None`: mesma regra do detalhe (`card_review_view`): nulo para cartão novo, negativo quando atrasado.
- `TermCounts`: `total, new, learning, review, mastered, leech, suspended, processing, failed, unrecognized, merge_pending` (inteiros).

## 3. Componentes e Módulos

### 3.1 Backend

| Arquivo | Mudança | Atende |
|---|---|---|
| `domain/progress.py` | novo: `summarize_streak`, `month_bounds` | RN-002, RN-008, RF-008 |
| `domain/review.py` | `DayCounters`, `DayGoal`, `day_goal`, `goal_queue_ids`, regra D6 em `_queues` | RN-005 |
| `adapters/db/models/study_day.py`, `review_log.py` | model novo; coluna `beyond_goal` | RN-001, RN-005 |
| `migrations/versions/0011_study_days.py` | tabela, coluna, recuperação | RN-004 |
| `application/progress/record.py` | novo: `record_activity`, `release_activity` | RN-001, RN-004 |
| `application/progress/view.py` | novo: `get_streak`, `get_calendar` | RF-008, RF-009 |
| `application/review/{grade,undo,session}.py` | gravar e desfazer o dia; `beyond_goal`; contadores e meta | RN-004 a RN-006 |
| `application/practice/submit.py` | gravar o dia junto com a tentativa | RN-001 |
| `application/languages/overview.py` | `due_count = goal.remaining` | RF-003 |
| `application/terms/{list_terms,counts,dto}.py` | busca pela tradução; `due_in_days`; contagens | RF-014 a RF-016, RN-007 |
| `api/v1/progress.py`, `schemas/progress.py`, `router.py`, `terms.py`, `schemas/{terms,review}.py` | contratos do §4 | — |

### 3.2 Frontend

| Pasta | Conteúdo |
|---|---|
| `src/index.css`, `src/fonts-ko.css` | tokens e fontes (§6.6) |
| `components/ui/` | `button`, `input`, `textarea`, `badge`, `card`, `select`, `sonner` ajustados; novos pelo CLI do shadcn: `skeleton`, `tabs`, `dropdown-menu`, `collapsible`, `switch`, `dialog` |
| `components/brand/` | `Logo.tsx` (ícone em paths) e `Wordmark.tsx` |
| `components/feedback/` | `EmptyState`, `ErrorState`, `Notice`, `StatusPill`, `skeletons.tsx` |
| `components/layout/` | `AppShell`, `NavFrame`, `BottomNav`, `Sidebar`, `PageHeader`, `FocusFrame` |
| `lib/useIsDesktop.ts` | `useIsDesktop()` (1024 px) e `useIsWide()` (1280 px), com `matchMedia` e `useSyncExternalStore` |
| `features/progress/` | `queries.ts`, `StreakCard`, `StreakMiniCard`, `WeekStrip`, `GoalBar`, `StreakScreen`, `StreakCalendar`, `streak-text.ts`, `month.ts` |
| `features/home/` | `HomeScreen`, `VocabularyCounts`, `FirstSteps` |
| `features/review/`, `terms/`, `practice/`, `settings/`, `auth/`, `enrichment/`, `languages/` | telas refeitas; hooks e chamadas à API preservados |

Rotas: nova `/streak`; `/` passa a renderizar `HomeScreen`; as demais continuam (§6.5). Saem `ReviewHome`, `Reveal`, `GradeHelp` (o texto vai para o menu) e a dependência `@fontsource-variable/geist`.

## 4. Interfaces

Todas exigem sessão (`401` sem ela) e só leem dados do próprio usuário. Só há acréscimos: a interface atual continua funcionando.

### 4.1 `GET /api/v1/progress` — novo (conta)

```json
{
  "today": "2026-12-22",
  "situation": "studied_today",
  "current_streak": 12,
  "best_streak": 21,
  "total_days": 46,
  "first_day": "2026-11-03",
  "week": [{"date": "2026-12-21", "studied": true}]
}
```

`week` tem sempre 7 itens: do primeiro dia da ofensiva atual em diante (sem ofensiva, a partir de hoje) ou, com 7 dias ou mais, os 7 até hoje (FRD, RF-008; até 2026-12-28, ia de segunda a domingo). O cliente usa `today` do servidor, nunca o relógio do aparelho (usuário em outro fuso, FRD §7.3).

### 4.2 `GET /api/v1/progress/calendar?month=2026-12` — novo (conta)

`month` com padrão `^20\d{2}-(0[1-9]|1[0-2])$`; fora disso, `422`. Resposta: `{"month": "2026-12", "days": ["2026-12-01", "2026-12-02"]}`, em ordem crescente. Mês sem estudo ou futuro devolve lista vazia.

### 4.3 `GET /api/v1/terms/counts` — novo (idioma ativo)

Resposta com os campos de `TermCounts`. Não aceita busca nem filtro (RF-015). **Declarar antes de `/terms/{term_id}`**: depois dela, o FastAPI tenta ler `counts` como UUID e responde `422`.

### 4.4 `GET /api/v1/terms` — alterada

- `q` procura também na tradução principal, com a mesma unificação de aspas e `ILIKE`.
- `items[].review.due_in_days: int | null`.

### 4.5 Sessão, nota e desfazer — `summary` alterado

```json
"goal": {"done": 8, "total": 12, "remaining": 4, "beyond": 0},
"answers_today": 18,
"correct_today": 15
```

`goal` não depende de `extend`: é igual nos dois modos. A % é calculada no cliente: `Math.round(100 * correct / answers)`; sem respostas, não aparece.

### 4.6 `GET /api/v1/languages`

`studying[].due_count` passa a ser `goal.remaining` do idioma.

## 5. Gestão de Estado

### 5.1 Dia estudado

| Evento | Efeito em `study_days` | Transação |
|---|---|---|
| Nota gravada | cria com 1 ou soma 1 no dia de `now` | a mesma da nota |
| Frase avaliada e gravada | idem | a mesma da tentativa |
| Avaliação falhou, ou a rodada sumiu | nada (`rollback`) | — |
| Desfazer nota | subtrai 1 no dia de `log.reviewed_at`; em 1, apaga a linha | a mesma do desfazer |
| Excluir termo, cartão, rodada ou fundir termos | nada | — |

O desfazer usa o dia **do log**, não o de agora: uma nota das 23:59 desfeita às 00:01 libera o dia anterior.

### 5.2 Concorrência

- `INSERT ... ON CONFLICT DO UPDATE SET activity_count = study_days.activity_count + 1`: notas simultâneas em dois aparelhos somam 2 e marcam um dia só.
- `release_activity` lê a linha com `FOR UPDATE` antes de decidir entre subtrair e apagar.
- Ordem das travas: cartão, depois o dia. A prática trava só o dia. Não há ciclo.

### 5.3 Cache no cliente

| Evento | Invalida |
|---|---|
| Nota, desfazer | outras sessões (como hoje), `progress`, `progress/calendar`, `terms/counts`, lista |
| Suspender ou reativar | sessão, lista, contagens |
| Tentativa avaliada | `progress`, `progress/calendar`, histórico (como hoje) |
| Capturar, importar, editar, excluir, reprocessar, fundir | lista, contagens; a sessão quando o termo sai |
| Configurações | como hoje + contagens |
| Troca de idioma | tudo, menos `auth/me` (como hoje) |

Helpers únicos: `invalidateProgress(queryClient)` em `features/progress/queries.ts` e `invalidateTerms(queryClient)` em `features/terms/useTermMutations.ts`. No modo foco essas consultas não estão montadas, então invalidar não gera requisição entre cartões (critério 13). Ao voltar ao app no dia seguinte, o `refetchOnWindowFocus` padrão, com `staleTime` de 30 s, atualiza tudo.

### 5.4 Meta (FRD §6.2)

| Situação | Condição no cliente |
|---|---|
| Sem termos | `counts.total === 0` |
| Preparando os primeiros | `counts.total > 0 && !summary.has_any_card` |
| Em andamento | `goal.remaining > 0` |
| Limite atingido | `goal.remaining === 0 && goal.beyond > 0` |
| Em dia | `goal.remaining === 0 && goal.beyond === 0`; sem a barra se `goal.total === 0` |

## 6. Lógica de Negócio

### 6.1 Ofensiva (`domain/progress.py`; RN-002, RN-008)

```python
def summarize_streak(days: Collection[date], today: date) -> StreakSummary:
    ordered = sorted(d for d in set(days) if d <= today)
    runs = grupos de dias consecutivos, como (início, fim, tamanho)
    current_run = último grupo, se fim em {today, today - 1 dia}; senão None
    current = tamanho de current_run ou 0
    previous_best = maior tamanho entre os demais grupos, ou 0
    best = max(current, previous_best)
    studied_today = today em ordered

    if not ordered:                      NEVER
    elif current == 0:                   BROKEN
    elif not studied_today:              PENDING_TODAY
    elif previous_best > 0 and current == previous_best + 1:  NEW_RECORD
    else:                                STUDIED_TODAY
```

`NEW_RECORD` vale só no dia da ultrapassagem: no dia seguinte, `current` já é `previous_best + 2`. Sem ofensiva anterior, nunca aparece.

### 6.2 Contadores do dia (`application/review/session.py: day_counters`)

Uma consulta no lugar das duas atuais, com os mesmos filtros (`user_id`, `reviewed_at >= day_start_utc(now)`, cartões do idioma):

```sql
SELECT card_id, bool_or(was_new), bool_or(beyond_goal),
       count(*), count(*) FILTER (WHERE rating <> 'again')
GROUP BY card_id
```

`new_done` = cartões com `was_new`; `reviews_done` = os demais (igual a hoje). `extra_ids` = cartões com `beyond_goal`. `answers` e `correct` somam as linhas, inclusive repetições e extras (RN-006).

### 6.3 Regra dos novos depois dos extras (D6)

Em `_queues`, só no modo normal:

```python
extras_used = bool(counters.extra_ids)
new_allowed = extend or (not extras_used and len(day_due) <= review_room)
new_today = new[:new_room] if new_allowed else []
```

Com `extend=True`, `len(day_due) <= review_room` já era sempre verdadeiro: nada muda. Desfazer o único extra do dia libera os novos de novo.

### 6.4 Meta do dia (`domain/review.py: day_goal`; RN-005)

```python
def day_goal(candidates, counters, settings, now) -> DayGoal:
    q = _queues(candidates, counters, settings, now, extend=False)
    queue = ids de q.minute_due + q.minute_ahead + q.reviews + q.new_today
    remaining = queue - counters.extra_ids
    done = counters.graded_ids - counters.extra_ids - remaining
    beyond = q.beyond_limit + len(queue & counters.extra_ids)
    return DayGoal(len(done), len(done) + len(remaining), len(remaining), beyond)
```

- `minute_ahead` entra sempre, mesmo com outros cartões na fila: um cartão que volta em 10 minutos ainda não está feito. Os passos do FSRS vão até 15 min, dentro da janela de 20, então `remaining == 0` coincide com "sessão normal sem cartões da meta".
- Um extra que recebeu Again volta em minutos: conta em `beyond`, não em `remaining`.

Exemplos obrigatórios nos testes (limite de 10 revisões, 5 novos):

| Cenário | done / total / remaining / beyond |
|---|---|
| 12 na fila, 8 concluídos | 8 / 12 / 4 / 0 |
| 3 na fila; 1 recebeu Again e volta em 10 min | 0 / 3 / 3 / 0 |
| o mesmo, depois de Good no retorno | 1 / 3 / 2 / 0 |
| 10 feitas, 18 vencidas a mais | 10 / 10 / 0 / 18 |
| idem, depois de 1 extra com Good | 10 / 10 / 0 / 17 |
| idem, depois de 1 extra com Again | 10 / 10 / 0 / 18 |
| todos os 18 extras feitos, 5 novos esperando | 10 / 10 / 0 / 0 |
| cartão feito hoje e depois suspenso | continua em done |

### 6.5 Marcação do extra (`application/review/grade.py`)

```python
# antes de aplicar a nota; só com extend, para não custar nada na sessão normal
beyond_goal = extend and card.id not in goal_queue_ids(candidates, counters, settings, now)
```

`goal_queue_ids` devolve a fila do modo normal (o `queue` acima). O retorno de um cartão da meta está nela, então não é marcado. O retorno de um extra também está; ele continua extra porque a consulta usa `bool_or`. Um extra de ontem que volta hoje conta na meta de hoje.

`get_review_settings(db, user_id, language)` é necessário aqui: `grade_card` hoje usa as configurações globais, sem os limites do idioma.

### 6.6 Design system

**Tokens** (`:root` em `src/index.css`, hexadecimais da identidade):

| Token shadcn | Valor | Token novo | Valor |
|---|---|---|---|
| `background` | `#F7F7FB` | `primary-strong` | `#3F31B0` |
| `card`, `popover` | `#FFFFFF` | `coral` | `#FF7A59` |
| `foreground` e `*-foreground` de superfícies | `#22184F` | `highlight` | `#FFE08A` |
| `primary` / `primary-foreground` | `#5B4BDB` / `#FFFFFF` | `streak` / `streak-text` | `#F0603A` / `#C2410C` |
| `secondary`, `accent` / foreground | `#ECE9FF` / `#5B4BDB` | `streak-soft` / `streak-on-soft` | `#FFE7DF` / `#8A2F14` |
| `muted` / `muted-foreground` | `#E9E7F5` / `#5E5A78` | `success` / `-text` / `-soft` | `#1F9D6B` / `#14694A` / `#E0F5EC` |
| `border`, `input` | `#E3E1F0` | `warning` / `-text` / `-soft` | `#B76E00` / `#9A5B00` / `#FFF3D6` |
| `ring` | `#5B4BDB` | `danger` / `-text` / `-soft` | `#D93A4A` / `#B42335` / `#FBE3E6` |
| `destructive` | `#B42335` | | |

Cada token novo ganha `--color-*` no `@theme inline`. Raios: `--radius: 0.875rem` (14 px, botões e campos) e `--radius-xl: 18px` (cartões). O bloco `.dark` não é redesenhado nem usado. O `Toaster` passa a `theme="light"`: hoje ele segue o sistema e ficaria escuro num celular em modo escuro.

Correções aos mockups, exigidas pela RN-009:
- `#C2410C` sobre `#FFE7DF` dá 4,38:1: sobre o fundo coral suave, usar `streak-on-soft` (7,1:1).
- Os dias não estudados do calendário usam `#8F8AA8` (3,3:1): usar `muted-foreground`.
- Texto sobre coral cheio é tinta (`#22184F`, 6,2:1), nunca branco.
- Chips (36 px) e botões de áudio (32 px) mantêm o tamanho visual, com área de toque de 44 px (`after:absolute after:-inset-*`).
- Barras de força: os mockups mostram 4 níveis; a regra da E3 tem **5** e não muda. Cores: 1 `danger`, 2 `streak`, 3 `#E8A200`, 4 e 5 `success`; vazias em `muted`; `aria-label="Força N de 5"`.

**Tamanhos do `Button`**: `default` 44 px, `lg` 52 px, `sm` 36 px com área de toque de 44 px, `icon` 44 px. O primário tem sombra `0 3px 0 primary-strong`.

**Fontes** (`@fontsource` 5.3.1, OFL; pesos medidos em woff2):

| Uso | Pacote | Arquivos | Peso |
|---|---|---|---|
| Títulos e números | `@fontsource-variable/space-grotesk` | latim variável | 22 KB |
| Texto latino | `@fontsource-variable/ibm-plex-sans` | latim variável (+ latim estendido sob demanda, 31 KB) | 46 KB |
| Hangul | `@fontsource/ibm-plex-sans-kr`, pesos 400 e 700 | 92 recortes por peso, ~12 KB cada, baixados só quando a letra aparece | ~100 KB por peso numa tela típica |

```css
--font-sans: "IBM Plex Sans Variable", "IBM Plex Sans KR", sans-serif;
--font-heading: "Space Grotesk Variable", "IBM Plex Sans Variable", "IBM Plex Sans KR", sans-serif;
--font-ipa: system-ui, "Noto Sans", sans-serif;
```

- Conferir no CSS de cada pacote o nome exato da família.
- **IPA**: nenhuma das duas fontes tem `ɪ`, `ʃ` ou `ɔ`. A pronúncia inteira usa `font-ipa`, para não misturar fontes dentro da palavra.
- **CSS do Hangul** (~119 KB, 27 KB comprimido) fica em `src/fonts-ko.css`, carregado com `import("./fonts-ko.css")` em `main.tsx`, para não atrasar a primeira pintura. `font-display: swap` já vem no pacote.
- **Service worker**: `workbox.globIgnores: ["**/ibm-plex-sans-kr-[0-9]*"]`. Os recortes ficam no cache HTTP: o `Caddyfile` já serve `/assets/*` como `immutable`.
- O peso 600 em Hangul cai no 700.

**Componentes compartilhados:**

| Componente | Contrato |
|---|---|
| `EmptyState` | `icon`, `title`, `description?`, `actions?`; ilustração com os dois balões do logo e um ícone Lucide |
| `ErrorState` | `what` ("os termos"), `onRetry`; `role="alert"`; "Não foi possível carregar *what*." + "Verifique sua conexão e tente de novo." + "Tentar de novo" |
| `Notice` | `tone: info \| warning \| danger`, `title`, `description?`, `action?`; `role="status"` ou `"alert"` (danger) |
| `StatusPill` | `tone`, `icon`, texto; nunca só cor |
| esqueletos | `ListSkeleton`, `DetailSkeleton`, `CardSkeleton`; contêiner com `role="status"` e texto "Carregando…" só para leitor de tela; animação desligada com `prefers-reduced-motion` |
| `ConfirmDialog` | o atual, com `description` e `confirmLabel` |

### 6.7 Navegação

| Destino | Celular (barra) | Desktop (menu) | Rota |
|---|---|---|---|
| Início | sim | sim | `/` |
| Revisar | sim | sim, com `goal.remaining` se > 0 | `/review` |
| Adicionar | "+" central, `aria-label="Adicionar termo"` | botão "Adicionar termo" | `/capture` |
| Praticar | sim | sim | `/practice` |
| Termos | sim | sim | `/terms` |
| Importar | aba "Lista" da captura e botão em Termos | sim | `/import` |
| Ofensiva | cartão do Início | cartão do Início e do menu | `/streak` |
| Configurações | topo do Início | rodapé do menu | `/settings` |

- Item ativo com `aria-current="page"`: Termos cobre `/terms/*`, Praticar cobre `/practice/*`, "+" cobre `/capture`.
- O menu tem 248 px, fixo, com rolagem própria. O conteúdo vai até 1040 px. O cartão resumido da ofensiva não aparece em `/` nem em `/streak`.
- A barra tem 72 px + `env(safe-area-inset-bottom)`. O conteúdo reserva essa altura, e os avisos (`Toaster`) sobem acima dela e da faixa de notas.
- Telas internas do celular (detalhe, histórico, rodada, configurações, ofensiva, captura) usam `PageHeader` com voltar.
- `/capture` aceita `?tab=list` e `?term=...` (até 200 caracteres, fora disso ignorado). No celular, `/import` leva a `/capture?tab=list`; no desktop, `/capture?tab=list` leva a `/import`. Ambos com `replace`.
- Continuam valendo: `/review?extend=true`, os parâmetros `q`, `sort`, `status` e `mastery` de `/terms`, `?page` do histórico, `?redirect` do login, a volta para a lista ao trocar de idioma numa rota de item e todos os atalhos de teclado da revisão.

### 6.8 Revisão em foco

- `AppShell`: em `/review`, devolve só `children`. `ReviewSession` escolhe a moldura:
  - carregando, com cartão ou com resumo depois de ao menos uma nota nesta visita: `FocusFrame`;
  - sem cartão logo ao abrir, ou erro ao carregar: `NavFrame` com o estado vazio ou de erro.
- `FocusFrame`: fechar ("Encerrar revisão", leva a `/`), barra e texto de progresso, "Desfazer", menu "⋯". Coluna de 720 px no desktop.
- Progresso: `goal.done/goal.total`. Em extras (`extend`, ou `goal.remaining === 0` com cartão na tela): "Extras · *N* restantes", com `goal.beyond`, sem barra. Com `goal.beyond === 0`, só "Extras": são os novos liberados pela D6, que não entram na contagem para o Início continuar mostrando "Tudo em dia".
- Faixa inferior única (`ActionBand`): "Mostrar resposta" no reconhecimento e na escuta; "Dica" e "Enviar" na lacuna; quatro notas depois da resposta; vazia na múltipla escolha antes da resposta. Mesma altura nos estados, para o layout não saltar.
- Notas: destaque na sugerida ou, sem sugestão, em Good, como hoje. No desktop, `<kbd>` com 1 a 4, "Espaço" e "Enter".
- Menu "⋯": "O que significa cada nota" (abre diálogo com o texto de `RATINGS[].help`) e "Suspender cartão".
- Na múltipla escolha respondida, o verso aparece logo abaixo das opções, como hoje. O link "Ver o verso do cartão" do mockup não é feito: a F-08 define o verso como parte do fim comum.
- Tocar no cartão deixa de ser a forma visível de revelar, mas continua funcionando.

### 6.9 Prévia da importação

```
desktop: a cada mudança de texto ou link
  descartar a prévia; cancelar o temporizador e a requisição em curso (AbortController)
  texto vazio, ou mais de 1.000 linhas não vazias: não pedir
  depois de 500 ms: pedir a prévia com { body, seq }
resposta: aceitar só se seq é a atual
importar habilitado: prévia aceita, do texto e link atuais, com ao menos uma linha válida
```

Conta linhas não vazias, como `parse_bulk_text`. O envio usa o `body` que gerou a prévia. No celular, o mesmo fluxo é disparado pelo botão "Pré-visualizar *N* termos".

### 6.10 Configurações

- O formulário guarda o último valor salvo; `dirty` é a comparação campo a campo. A barra "Alterações não salvas" só aparece com `dirty`, acima da navegação no celular.
- Saída: `useBlocker` do TanStack Router com `enableBeforeUnload` e `ConfirmDialog` ("Descartar alterações?").
- Trocar o idioma não navega e remontaria o formulário. Um sinal de módulo (`unsaved-settings.ts`, `useSyncExternalStore`) faz o `LanguageSwitcher` pedir a mesma confirmação. "Sair" também.
- Erro num campo de "Avançado" abre o bloco e leva o foco ao campo. "Avançado" é `Collapsible` no celular e aberto no desktop.
- "Ver limite" leva a `/settings#ai`.

### 6.11 PWA

- `name` e `short_name`: "Nexo"; `theme_color`: `#5B4BDB`; `background_color`: `#F7F7FB`. `index.html`: título "Nexo", `theme-color` igual. `lang`, `display`, `start_url` e caminho do manifesto não mudam; sem `id` (D14).
- Ícones a partir de `docs/redesign/assets/nexo-icon.svg`, com as letras convertidas em paths (Space Grotesk 700 e IBM Plex Sans KR 700, com fontTools fora do repositório; só o SVG resultante é versionado). Dois SVGs em `frontend/icons/`: `icon.svg` e `maskable.svg` (fundo cheio, balões dentro do círculo central de 80%). PNGs e `favicon.ico` com o `@vite-pwa/assets-generator` já instalado, com os **mesmos nomes** em `public/`. Favicon de 16 px: só o balão coral com "n", se o "넥" não ler.
- **Efeito em quem já instalou** ([documentação do Chrome](https://web.dev/articles/manifest-updates)):
  - Android: na abertura, o Chrome confere o manifesto no máximo uma vez por dia. Nome, ícone e cor novos só entram com o app fechado, o aparelho carregando e em Wi-Fi; em geral, em um ou dois dias. Login e dados ficam. Dá para forçar em `about://webapks`.
  - Desktop: nome e cor atualizam; o ícone pode exigir reinstalar.
  - O conteúdo segue o fluxo atual: "Nova versão disponível · Atualizar". Até tocar, a interface antiga continua funcionando com a API nova.

### 6.12 Telas: comportamento que o mockup não mostra

- **Início**: três consultas independentes (sessão, progresso, contagens). Falha no progresso mostra o erro só naquele bloco. Em "Preparando seus primeiros cartões", recarrega a cada 3 s enquanto `counts.processing > 0`.
- **Fim da sessão**: a ofensiva vem de `/progress`, com esqueleto só naquele bloco; se falhar, ele some e o resto continua. Cartões feitos = `done_reviews + done_new` (inclui extras).
- **Ofensiva**: faixa entre dois dias estudados vizinhos, dentro da mesma linha da semana. Cada dia tem `aria-label` "22 de dezembro, hoje, estudado". Desktop: mês atual e anterior; com um só mês disponível, mostra um.
- **Termos**: cada chip define `mastery` **ou** `status` e zera o outro. "Em preparo" = `processing`. URL antiga com filtro sem chip (`ready`, `no_card`) continua filtrando e mostra "Ver todos". Seleção do painel em `?selected=<id>`; abaixo de 1280 px, a linha abre o detalhe. "Na fila" = `pending`; "Preparando…" = `enriching`.
- **Detalhe**: abas com `keepMounted`. A frase de contexto aparece só em "Origem", com o áudio; as notas também ficam ali. Continuam existindo: fusão pendente, "Há contexto novo", "Corrigido de", "Forma base", "Gerar de novo" do áudio, formas por nível de fala do coreano, edição do enriquecimento, das frases e das ocorrências.
- **Avaliação**: *X* = termos com veredito `good`; *Y* = total de termos da rodada.
- **Rodada**: abas "Tentativa 1…N", a última aberta.

## 7. Tarefas de Implementação

Em todas: `just lint`, `just typecheck` e testes relevantes verdes. Mudou rota ou schema: `just gen-client` e frontend compilando.

### 7.1 Sessões de desenvolvimento

| Sessão | Tarefas | Entrega | Leitura inicial | Modo |
|---|---|---|---|---|
| **PR 1** | | | | |
| 1 | T-001, T-002 | Ofensiva e meta no domínio; migração com os dias recuperados | §1.2, §2, §6.1, §6.3, §6.4, T-001, T-002; `domain/review.py` (sessão), `models/review_log.py`, `migrations/versions/0010_exercise_ladder.py` (início), `tests/unit/test_review_session.py`, `tests/integration/test_migrations.py` (um caso) | autônoma |
| 2 | T-003, T-004 | Dias gravados e desfeitos; meta e acertos na sessão | §4.5, §4.6, §5.1, §5.2, §6.2, §6.5, T-003, T-004; `application/review/{grade,undo,session}.py`, `application/practice/submit.py`, `application/languages/overview.py`, `schemas/review.py`, `test/handlers.ts` | autônoma |
| 3 | T-005, T-006 | Rotas de progresso, calendário e contagens; busca pela tradução | §2.6, §4.1 a §4.4, T-005, T-006; `application/terms/list_terms.py`, `api/v1/terms.py`, `api/v1/router.py`, `tests/api/test_isolation.py` | autônoma |
| 4 | T-007 | ADR 0020, documentação e PR 1 | §1.2, §9, T-007; `docs/adr/0016-*.md`, `AGENTS.md` | manual |
| — | T-008 | Merge, deploy e conferência dos dias | T-008 | operacional |
| **PR 2** | | | | |
| 5 | T-009, T-010 | Tokens, fontes, componentes `ui`, logo, ícones e manifesto | §6.6, §6.11, T-009, T-010; `index.css`, `vite.config.ts`, `main.tsx`, `components/ui/{button,sonner}.tsx` | autônoma |
| 6 | T-011, T-012 | Estados vazio, erro, aviso e esqueleto; login | §6.6 (componentes), T-011, T-012; `features/auth/LoginForm.tsx`, `routes/login.tsx`, `features/terms/ConfirmDialog.tsx` | autônoma |
| 7 | T-013, T-014 | Peças do progresso; navegação nova | §4.1, §5.3, §6.7, T-013, T-014; `AppShell.tsx`, `LanguageSwitcher.tsx`, `routes/_authenticated*`, `test/{setup,render,handlers}.ts*` | autônoma |
| 8 | T-015, T-016 | Revisão em modo foco, com todos os exercícios | §6.8, T-015, T-016; `features/review/*` (sem testes de unidade puros) | autônoma |
| 9 | T-017, T-018, T-019 | Início, fim da sessão, estados da revisão e calendário | §5.4, §6.12, T-017 a T-019; `features/progress/*`, `ReviewHome.tsx`, `SessionSummary.tsx` | autônoma |
| 10 | T-020, T-021 | Lista de termos no celular e no desktop | §6.12 (Termos), T-020, T-021; `TermList*`, `search-params.ts`, `routes/_authenticated/terms/index.tsx` | autônoma |
| 11 | T-022, T-023 | Detalhe do termo e seus estados | §6.12 (Detalhe), T-022, T-023; `TermDetail.tsx`, `features/enrichment/*`, `ReviewBlock.tsx`, `OccurrenceItem.tsx` | autônoma |
| 12 | T-024, T-025 | Captura em abas; importação com prévia automática | §6.7 (captura), §6.9, T-024, T-025; `CaptureForm.tsx`, `BulkImport.tsx`, `routes/_authenticated/{capture,import}.tsx` | autônoma |
| 13 | T-026, T-027 | Prática, avaliação, histórico e rodada | §6.12, T-026, T-027; `features/practice/*.tsx`, `labels.ts` | autônoma |
| 14 | T-028, T-029 | Configurações; varredura final | §6.10, T-028, T-029; `features/settings/*`, `LanguageSwitcher.tsx` | autônoma |
| 15 | T-030 | Conferência visual, documentação e PR 2 | §9, T-030 | manual |
| — | T-031 | Merge, deploy e validação em produção | T-031 | operacional |

**Execução autônoma** (blueprint commitado e árvore limpa):

```
/blueprint-sessions docs/redesign/blueprint-redesign.md 1 2 3 --fix-medium
/blueprint-sessions docs/redesign/blueprint-redesign.md 5 6 7 8 9
/blueprint-sessions docs/redesign/blueprint-redesign.md 10 11 12 13 14
```

O primeiro lote tem regra de negócio sensível, por isso o `--fix-medium`. O segundo só começa depois do merge do PR 1, na branch `feat/F-12-redesign`. Se o limite de uso apertar, corte o segundo lote depois da sessão 7.

**Abertura manual:**
> Implemente a sessão *N* do blueprint `docs/redesign/blueprint-redesign.md` (T-xxx) com a skill feature-development.

**Encerramento de toda sessão:** `just lint`, `just typecheck` e `just test` verdes; commit (no workflow, pelo agente; na manual, só depois da aprovação); desvios no corpo do commit e numa nota "Ajuste na implementação" na tarefa.

**Mockups nas sessões 5 a 14.** Canvas "Mockups do Nexo", slug `ac7700f7-a814-4289-b085-365c0b16854d`, só leitura: `read_file` do conector `claude-artifacts` com `paths` em `project/<Quadro>.dc.html`. Cada tarefa lista os seus quadros: leia só esses. Se o conector não estiver disponível, siga este blueprint e registre a comparação visual em `manual_checks`; não é motivo para parar. O FRD vale sobre o mockup, e o §6.6 lista as correções. Os quadros trazem itens que **não** entram: "Esqueci minha senha", "Cadastrar com o Google", "Escreva em português" e os quadros `CapturarPt`.

**Fidelidade aos quadros (sessões 10 a 14).** A tela pronta deve ficar igual ao quadro, no celular (360 px) e no desktop. Leia no HTML do quadro as medidas (tamanhos, espaços, raios, cores, ícones, textos e ordem dos blocos) e use-as; não aproxime pelo componente que já existe. A revisão confere o código contra o quadro do mesmo jeito. Só valem como diferença o FRD, o §6.6 e os itens que não entram; qualquer outra vai para a nota "Ajuste na implementação", com o motivo.

> **Ajuste depois das sessões 5 a 9 (2026-12-22):** as telas prontas foram comparadas com os quadros no navegador e corrigidas. Valem para as próximas sessões: `StatePanel` (base de `EmptyState` e `ErrorState`, em cartão no desktop), `EmptyState` com `tone="success"`, `StreakBadge` (chama apagada sem ofensiva), `components/icons.tsx`, `PageHeader` com `desktopBack` e `buttonVariants` com merge de classes (nos links, o contorno perdia a borda). Diferenças que ficam: intervalos em "1 d" (RN-017 da E3), 0,75× também no verso do celular (RF-008 da E4), sem "Ver o verso do cartão" (§6.8), texto do limite sem o número de revisões (T-018), sem "Meta de hoje" com total zero (FRD §6.2), IPA em `font-ipa` e dias futuros em `muted-foreground` (§6.6).

> **Ajuste depois das sessões 10 a 14 (2026-12-22):** as telas novas também foram comparadas com os quadros no navegador (celular e desktop) e corrigidas. `StatePanel`, `EmptyState` e `ErrorState` ganharam `inline`, para caber abaixo de busca e filtros; `PageHeader` ganhou `note`. Com falha na lista inteira, Termos mostra só o título e o erro; com busca ou filtro, os controles ficam. O campo de importação tem altura fixa e rola por dentro. Em preparo, a ocorrência só aparece quando traz algo além da frase de "Onde você viu" (link, notas ou outra ocorrência). Em Configurações, qualquer erro ao salvar leva o foco ao campo, e o erro geral aparece na barra. Diferenças que ficam: tabela também com avisos no desktop (T-021), contagem em todos os chips (RF-015), sem "Gravar" antes de enviar (T-026) e barra inferior na captura, na avaliação e em Configurações.

**Checagens manuais (pendências para o usuário):**
- **1**: `just migrate` com os dados locais; conferir `study_days`.
- **5**: ícones em 16 px, 192 px e recorte circular; acentos e Hangul com a fonte certa.
- **7, 8**: navegação e revisão completas em 360 px e 1280 px, com teclado coreano na lacuna.
- **9 a 14**: cada tela contra os quadros, em inglês e coreano.

### 7.2 Fase A — Backend (PR 1)

#### T-001 — Ofensiva e meta no domínio
- **O que:** `domain/progress.py` (§2.4, §6.1); `DayGoal`, `day_goal`, `goal_queue_ids`, campos novos de `DayCounters` e `SessionSummary`, regra D6 em `_queues` (§2.5, §6.3, §6.4). `plan_session` preenche `goal`, `answers_today` e `correct_today`.
- **Dependências:** nenhuma. **Complexidade:** Média.
- **Aceite:** RN-002, RN-005, RN-008; todos os exemplos do §6.4.
- **Testes (unit):** ofensiva vazia, 1 dia, só ontem, anteontem, buraco no meio, virada de mês e de ano, recorde igual, ultrapassado hoje e ontem, primeira ofensiva sem "novo recorde", dia futuro ignorado; semana começando na segunda, com hoje no domingo e na segunda; tabela do §6.4; `goal` igual com e sem `extend`; novos bloqueados depois de extra no modo normal e liberados em `extend`.

#### T-002 — Migração `0011_study_days` e modelos
- **O que:** §2.1 a §2.3. `make_study_day` em `tests/factories.py`.
- **Dependências:** nenhuma. **Complexidade:** Média.
- **Aceite:** RN-004, critério 9. `alembic` sem diferença entre modelos e banco.
- **Testes (integration):** partindo da `0010`, com revisões e tentativas: 02:59 UTC cai no dia anterior e 03:00 UTC no mesmo dia; revisão e prática no mesmo dia somam uma linha com 2; dois usuários separados; dois idiomas no mesmo dia, uma linha; banco vazio; descer e subir; `CHECK` recusa 0; excluir usuário apaga os dias.

#### T-003 — Gravar e desfazer o dia estudado
- **O que:** `application/progress/record.py`; chamadas em `grade_card`, `undo_review` e `_submit`, antes do `commit` de cada um (§5.1, §5.2). `beyond_goal` em `grade_card` (§6.5).
- **Dependências:** T-001, T-002. **Complexidade:** Média.
- **Aceite:** RN-001, RN-004; critérios 2 e 5.
- **Testes:** *api*: nota cria o dia; segunda nota soma; frase avaliada marca; reenvio soma; avaliação falha, captura, importação e sorteio não marcam; desfazer a única nota apaga o dia; desfazer com prática no mesmo dia mantém; **excluir o termo A revisado hoje e desfazer a nota do termo B mantém o dia**; excluir termo e rodada mantém; nota 23:59 desfeita 00:01; `beyond_goal` nas combinações do §6.5. *integration*: duas notas simultâneas somam 2; rodada excluída durante a avaliação não marca o dia.

#### T-004 — Meta e acertos na sessão
- **O que:** `day_counters` numa consulta (§6.2); `summary` (§4.5); `due_count` (§4.6); `just gen-client`; `emptySummary()` e `test-data.ts` com os campos novos.
- **Dependências:** T-001, T-003. **Complexidade:** Média.
- **Aceite:** RN-003, RN-005, RN-006; critérios 6 e 7. Sessão normal sem consultas a mais.
- **Testes (api):** Again e depois Good no mesmo cartão: 1 na meta, 2 respostas, 50%; extras não mexem na meta e contam nos acertos; novos não entram depois dos extras; desfazer devolve tudo; idiomas separados; suspender muda o total. Ajustar `test_due_count_matches_session_total_per_language` para comparar com `goal.remaining`. `test_review_counters.py` continua valendo.
- **Ajuste na implementação:** `_candidates` passou a ser público (`review_candidates`), porque a marcação do extra em `grade.py` também o usa. `test_review_counters.py` segue com os mesmos cenários, mas compara só `new_done` e `reviews_done` (o `DayCounters` ganhou campos); os campos novos têm um caso próprio.

#### T-005 — `GET /progress` e `GET /progress/calendar`
- **O que:** §4.1, §4.2; `application/progress/view.py`; rotas, schemas e registro no `router.py`.
- **Dependências:** T-001, T-002. **Complexidade:** Baixa.
- **Aceite:** RF-008, RF-009, RN-003.
- **Testes (api):** cada situação; hoje pelo `FakeClock` às 23:59 e 00:01 de Brasília; trocar o idioma não muda; mês com, sem e futuro; `month` inválido 422; 401; isolamento em `test_isolation.py`.
- **Ajuste na implementação:** a leitura da ofensiva ficou em `get_progress` (não `get_streak`), que devolve também o `today` do servidor. Os limites do mês são calculados dentro de `get_calendar`, sem `month_bounds` no domínio.

#### T-006 — Contagens, busca pela tradução e próxima revisão
- **O que:** §2.6, §4.3, §4.4. `application/terms/counts.py` com `count() FILTER` reutilizando `_STATUS_FILTERS` e `_mastery_filter` (tornados públicos), sem repetir as regras. `just gen-client`.
- **Dependências:** nenhuma. **Complexidade:** Média.
- **Aceite:** RF-014 a RF-016, RN-007; critério 8.
- **Testes (api):** **para cada filtro, `counts` é igual ao `total` da lista filtrada**, com termos em todos os estados, suspensos, sem cartão, com fusão pendente e de outro idioma; `/terms/counts` não cai em `/{term_id}`; busca acha a tradução principal, não acha a do segundo sentido, escapa `%` e `_`, funciona sem enriquecimento; `due_in_days` nulo, zero, positivo e negativo.

#### T-007 — ADR, documentação e PR 1 (manual)
- **O que:** `docs/adr/0020-study-days-recorded.md` (dias gravados com contador, alternativas descartadas: derivar dos logs, `SET NULL` em `review_logs`, booleano); nota no ADR 0016 (meta, `beyond_goal`, D6); `docs/adr/README.md` e tabela do `AGENTS.md`; RN-009 no FRD da E3 com a mudança; overview (nome Nexo, F-12 inicial, `study_days`); plano de entregas (repaginação em andamento, dois PRs). Abrir o PR 1 com aprovação.
- **Dependências:** T-001 a T-006. **Complexidade:** Baixa.

#### T-008 — Deploy e conferência (operacional, com o usuário)
- Conferir que o backup do dia existe antes do merge.
- Depois do deploy, comparar `study_days` com a consulta do §2.3 e corrigir a janela de troca (R1).
- Revisar um cartão, desfazer e conferir o dia. Criar `feat/F-12-redesign` a partir da `main`.

> **Resultado (2026-12-22):** o usuário conferiu no app, em produção, que todos os dias estudados aparecem. A consulta do §2.3 não foi rodada na VPS, e desfazer uma nota não foi conferido à parte em produção (coberto por testes).

### 7.3 Fase B — Base visual e navegação (PR 2)

#### T-009 — Tokens, fontes e componentes `ui`
- **O que:** §6.6: tokens, raios, fontes, `fonts-ko.css`, `globIgnores`, tamanhos do `Button`, `Toaster` claro, componentes novos do shadcn. Remover a Geist.
- **Quadros:** `Main`, `Capturar`. **Dependências:** T-008. **Complexidade:** Média.
- **Aceite:** RF-001, RN-009. `pnpm build` gera um `sw.js` sem nenhum recorte `ibm-plex-sans-kr-<número>`; nenhuma requisição a `fonts.googleapis.com`.
- **Testes:** suíte existente verde. Teste de contraste dos pares texto/fundo dos tokens (função pura sobre os valores do CSS).
- **Ajuste na implementação:** `build.assetsInlineLimit` não embute fontes: o Vite punha 13 recortes pequenos de Hangul em base64 no CSS. As fontes variáveis entram pelo `wght.css` do pacote, que traz também os outros alfabetos (baixados só se usados, mas pré-cacheados). `next-themes` foi removido com o `Toaster` claro. `font-ipa` só foi declarado; a aplicação fica com as telas (T-016 e T-022). Abas, itens de menu, interruptor e botão de fechar do diálogo têm área de toque de 44 px já no componente base, e a aba inativa usa `muted-foreground` (RN-009).

#### T-010 — Logo, ícones e manifesto
- **O que:** §6.11; `Logo` e `Wordmark`; `index.html`; manifesto.
- **Quadros:** `Login` (só o logo). **Dependências:** T-009. **Complexidade:** Média.
- **Aceite:** RF-001. Nenhum `<text>` nos SVGs finais; arquivos de `public/` com os nomes atuais e as dimensões certas; manifesto sem `id`.
- **Testes:** `Logo` com nome acessível e modo decorativo.
- **Ajuste na implementação:** o favicon (`favicon.svg` e `favicon.ico`) usa só o balão coral com "n", como o §6.11 previa. Os PNGs foram gerados com configurações temporárias do `assets-generator` (sem margem, `icon.svg` para os transparentes e `maskable.svg` para o maskable e o apple-touch), não versionadas.

#### T-011 — Estados compartilhados
- **O que:** componentes do §6.6 e `ConfirmDialog` ampliado. "Tentar novamente" vira "Tentar de novo" onde a tela ainda não for refeita.
- **Quadros:** `Avisos`, `Carregando`, `ErroCarregar`, `TermosVazio`. **Dependências:** T-009. **Complexidade:** Média.
- **Aceite:** RF-024 a RF-026.
- **Testes:** papéis (`alert`, `status`), ação de nova tentativa, título como cabeçalho.
- **Ajuste na implementação:** o `ConfirmDialog` já aceitava `description` e `confirmLabel` e não mudou. `ui/skeleton` ganhou `motion-reduce:animate-none`; a ilustração dos balões fica em `components/feedback/BalloonArt.tsx`, com "+" no segundo balão do estado vazio e "x" no de erro. A frase "Nada do que você salvou foi perdido" do quadro `ErroCarregar` não entrou (o §6.6 define o texto).

#### T-012 — Login
- **O que:** RF-005: layouts dos quadros, mostrar/esconder senha (`aria-pressed`, "Mostrar senha"/"Esconder senha", sem perder o foco nem enviar), avisos de 401 e 429 com os textos do FRD.
- **Quadros:** `Login`, `LoginErro`, `DesktopLogin`. **Dependências:** T-010, T-011. **Complexidade:** Baixa.
- **Aceite:** RF-005; critério 12.
- **Testes:** alternar a senha; e-mail mantido no 401; 429; ausência dos dois itens da I-13; `redirect` preservado.
- **Ajuste na implementação:** o 401 mostra "E-mail ou senha inválidos" (sem ponto, como no FRD) com "Confira os dois e tente de novo." do quadro, e marca o campo de senha como inválido; o erro genérico passa a "Não foi possível entrar" + "Tente de novo.". O layout em duas partes fica em `routes/login.tsx`; a troca para lado a lado é em 1024 px.

#### T-013 — Peças do progresso
- **O que:** `features/progress/`: consultas e `invalidateProgress`; `streak-text.ts` (tabela do RF-008, singular com 1); `WeekStrip`, `StreakCard`, `StreakMiniCard`, `GoalBar`. Ligar as invalidações do §5.3 em `useReviewSession`, `useSubmitAttempt` e nas mutações de termos. Handlers padrão do MSW para as três rotas novas.
- **Quadros:** `Main`, `OfensivaVariacoes`, `DesktopTermos` (menu). **Dependências:** T-009, T-011. **Complexidade:** Média.
- **Aceite:** RF-008, RN-003, RN-009.
- **Testes:** textos das cinco situações, com 1 e N dias; dia de hoje tracejado e estudado, com rótulo acessível; `GoalBar` como `progressbar`; cada mutação invalida as chaves certas.

#### T-014 — Navegação nova
- **O que:** `useIsDesktop`, `useIsWide`; `NavFrame`, `BottomNav`, `Sidebar`, `PageHeader`, `AppShell` (§6.7, D12, D13); rota `/streak` provisória; `LanguageSwitcher` no menu (abre para cima) e no topo do Início; `Toaster` acima da barra. "Sair" vai provisoriamente para o topo de Configurações.
- **Quadros:** `Main`, `DesktopInicio`, `DesktopTermos`. **Dependências:** T-010, T-013. **Complexidade:** Alta.
- **Aceite:** RF-002, RF-003, RF-004 (moldura).
- **Testes:** `mockDesktop()` em `src/test/viewport.ts`, já que o `matchMedia` do `setup.ts` devolve sempre `false` (celular); links e destinos em cada layout, um só link por destino; item ativo por rota; contagem só no desktop e só se > 0; cartão do menu ausente em `/` e `/streak`; `/review` sem navegação.

> **Nota (implementação, sessão 7):** o topo do Início no celular (logo, idioma e configurações) é desenhado pelo `NavFrame` enquanto `/` ainda mostra o `ReviewHome`; a T-017 pode levá-lo para o `HomeScreen`. O "Sair" virou `features/auth/LogoutButton`, e o e-mail do usuário deixou de aparecer até o bloco de conta da T-028. O `StreakCard` recebe o progresso por prop (quem usa trata carregando e erro); o `StreakMiniCard` faz as próprias consultas e não aparece sem dados.

### 7.4 Fase C — Telas (PR 2)

#### T-015 — Moldura da revisão
- **O que:** §6.8: `FocusFrame`, `ActionBand`, `GradeButtons`, menu "⋯" com `dropdown-menu`, legenda em diálogo, `<kbd>` no desktop.
- **Quadros:** `RevisaoFrente`, `RevisaoVerso`, `DesktopRevisaoFrente`, `DesktopRevisaoVerso`. **Dependências:** T-014. **Complexidade:** Alta.
- **Aceite:** RF-004, RF-011, RF-012; critério 13.
- **Testes:** fechar leva a `/`; progresso da meta e modo extras, inclusive um novo com `goal.beyond` em 0; faixa em cada fase; atalhos inalterados, inclusive com o menu ou o diálogo aberto (não dão nota); `<kbd>` só no desktop. Os casos de `ReviewSession.test.tsx` sobre nota, desfazer, áudio e teclado **mantêm o comportamento testado**; só mudam os seletores.
- **Ajuste na implementação:** sem cartão logo ao abrir, a moldura já é a `NavFrame`, mas o conteúdo continua o `SessionSummary` até os estados vazios da T-018. `Sidebar` e `StreakMiniCard` consultam a sessão com `retryOnMount: false`: sem isso, a `NavFrame` do estado de erro refazia a consulta ao montar e a tela alternava de moldura sem parar. Os atalhos também ignoram teclas vindas de menu ou diálogo. A barra de progresso é própria do `FocusFrame` (a `GoalBar` tem rótulo). A `ActionBand` sobe com o teclado virtual (`useKeyboardInset`), porque no Chrome do Android ele cobre o que é fixo no rodapé; `interactive-widget` no viewport foi descartado porque também ergueria a barra de navegação nas telas com formulário. Em `/review`, os avisos ficam a 108 px da borda, também no desktop, para não cobrir as notas.

#### T-016 — Exercícios e verso
- **O que:** `CardFront`, `CardBack`, múltipla escolha, escuta, lacuna e resultado no visual novo. Resultado sempre com ícone e texto; termo com `highlight`; IPA com `font-ipa`.
- **Quadros:** `MultiplaEscolha`, `Escuta`, `Lacuna`, `DesktopLacuna`. **Dependências:** T-015. **Complexidade:** Média.
- **Aceite:** RF-013, RN-009.
- **Testes:** suítes `ReviewExercises`, `ReviewGap` e `CardBack` com seletores novos; nenhuma tradução antes da resposta, exceto a da frase da lacuna, que é o próprio enunciado (F-08).
- **Ajuste na implementação:** `AudioButton` ganhou `className` e `children` (botões grandes da escuta) e, em todas as telas, o visual `secondary` com 32 px e área de toque de 44 px nas frases (§6.6); o `SentenceAudio` afastou os dois botões para as áreas não se sobreporem. A múltipla escolha respondida ganhou a linha de resultado ("Certo!" ou "Resposta errada. A certa está marcada."). Na lacuna, "Dica" e "Enviar" ficam na faixa fixa, dentro do formulário. O link do verso é "Ver termo completo", como no quadro.

#### T-017 — Início
- **O que:** `HomeScreen` com os casos do §5.4, contagens com link para o filtro, "Problemáticos" só se > 0, atalho da prática com a quantidade lembrada (`loadTermCount`). Remove `ReviewHome`.
- **Quadros:** `Main`, `InicioEmDia`, `InicioVazio`, `DesktopInicio`. **Dependências:** T-013, T-014. **Complexidade:** Média.
- **Aceite:** RF-006, RF-007, RN-007; critérios 3 e 10.
- **Testes:** cada linha do §5.4; "Amanhã: cerca de *N* cartões"; falha só do progresso e só das contagens; conta vazia chega à captura; singular e plural.
- **Ajuste na implementação:** o topo do celular continua no `NavFrame`. Como no quadro `InicioEmDia`, o atalho "Praticar" some no celular quando o dia está em dia (o botão principal já leva à prática). A falha das contagens usa a mesma mensagem do progresso (FRD §7.2). Em "Preparando", a sessão também é consultada a cada 3 s e é invalidada quando o preparo termina. `GoalBar` ganhou a variante `large` para o desktop.

#### T-018 — Fim da sessão e estados de Revisar
- **O que:** resumo no modo foco e estados vazios de `/review` (§6.8, §6.12). `ContinueButton` vira "Continuar revisando · *N*", com `goal.beyond`.
- **Quadros:** `FimSessao`, `RevisaoVazia`, `RevisaoEmDia`, `RevisaoLimite`. **Dependências:** T-013, T-015. **Complexidade:** Média.
- **Aceite:** RF-010, RF-024, RN-006.
- **Testes:** resumo só depois de uma nota nesta visita; % arredondada e ausente sem respostas; falha do progresso não derruba o resumo; desfazer continua no resumo; três estados vazios com as ações do FRD §7.1.
- **Ajuste na implementação:** o texto do limite não cita o número de revisões nem "vencidos" (`goal.beyond` pode incluir novos, D6). No fim da sessão, os cartões feitos aparecem nos blocos "revisões" e "novos", como no quadro; no celular os botões ficam na faixa fixa, e do topo só resta o "Desfazer". `EmptyState` ganhou `badge`. A ofensiva do título é sempre buscada de novo ao abrir o resumo, com esqueleto até chegar: a do cache é a de antes da nota.

#### T-019 — Tela Ofensiva
- **O que:** `StreakScreen` e `StreakCalendar` (§6.12); aritmética de mês em `month.ts`, com strings `YYYY-MM`, sem `Date` local.
- **Quadros:** `Ofensiva`, `DesktopOfensiva`. **Dependências:** T-013, T-014. **Complexidade:** Média.
- **Aceite:** RF-009, RN-009.
- **Testes:** limites da navegação (primeiro mês e atual); um e dois meses; faixa que não liga domingo à segunda; `aria-label` dos dias; dia não clicável; nunca estudou; erro com nova tentativa.
- **Ajuste na implementação:** o cartão do topo mostra só "Hoje já conta" quando o dia está marcado, como no quadro (o recorde já aparece ao lado). Dia sem estudo é anunciado como "não estudado"; dia futuro, só com a data. Cada dia é um `role="img"` com `aria-label`.

#### T-020 — Lista de termos
- **O que:** chips com contagem (`aria-pressed`, rolagem horizontal), condicionais do RF-015 e da D9, ordenação discreta, linhas com termo, tradução, barras e selos, avisos de falha e de limite, estados vazios.
- **Quadros:** `Termos`, `TermosAvisos`, `TermosSemResultado`, `TermosVazio`. **Dependências:** T-014. **Complexidade:** Alta.
- **Aceite:** RF-014 (celular), RF-015, RF-016, RF-024.
- **Testes:** chip envia o filtro certo e limpa o outro; contagem não muda com a busca; condicionais só com > 0; URL antiga com `no_card`; "Adicionar "*busca*"" leva a `/capture?term=`; recarga a cada 3 s mantida; selos por situação, sem "Em revisão".
- **Ajuste na implementação:** contagem em todos os chips também no celular (RF-015; o quadro `Termos` só a mostra em "Todos"). O estado de linha em preparo segue `TermosAvisos` ("Na fila"/"Preparando…"), não o "Processando" de `Termos`. Barras de força com 5 níveis e as cores do §6.6. Filtro sem resultado e sem busca (sem quadro) mostra "Nenhum termo neste filtro" com "Ver todos". Busca sem resultado com filtro ativo (sem quadro nem linha no FRD) mostra "Nenhum termo com “busca” neste filtro" com "Ver todos" e "Limpar busca", sem "Adicionar", porque o termo pode existir fora do filtro. Os selos substituem as barras. `TermList` passou a ser a tela inteira; `filters.ts`, `TermRows`, `TermPills` e `secondary-text.ts` são novos. O `?term` de `/capture` foi adiantado da T-024 para o botão "Adicionar" funcionar (faltam abas e redirecionamentos).

#### T-021 — Termos no desktop
- **O que:** tabela semântica (`table`) e painel lateral em 1280 px, com `?selected`. O painel reutiliza a consulta do detalhe e tem "Abrir termo completo".
- **Quadros:** `DesktopTermos`, `DesktopTermosAvisos`. **Dependências:** T-020. **Complexidade:** Média.
- **Aceite:** RF-014 (desktop).
- **Testes:** colunas; `due_in_days` pelo `formatDue`; seleção na URL; termo selecionado excluído ou fora do filtro; abaixo de 1280 px sem painel.
- **Ajuste na implementação:** a tabela aparece a partir de 1024 px (RF-014) e o painel a partir de 1280 px. `DesktopTermosAvisos` mostra linhas em cartão; mantida a tabela (RF-014), com o aviso acima, o selo na coluna "Força" e o motivo na coluna "Tradução". Sem `?selected`, ou com o termo excluído ou fora do filtro, o painel mostra o primeiro da lista. O `NavFrame` tira a largura máxima e o espaçamento em `/terms` a partir de 1280 px, para o painel ir até a borda. A frase do painel é a primeira de contexto (senão, o primeiro exemplo), com o termo marcado no cliente.

#### T-022 — Detalhe do termo
- **O que:** cabeçalho com significado, faixa da revisão, abas, menu "⋯" (editar, reprocessar, suspender ou reativar, excluir), tradução visível (remove `Reveal`), conforme o §6.12.
- **Quadros:** `TermoDetalhe`, `DesktopTermoDetalhe`. **Dependências:** T-014. **Complexidade:** Alta.
- **Aceite:** RF-017.
- **Testes:** tradução visível sem toque; abas com contagem; ações do menu; frase de contexto só em "Origem"; todos os avisos e edições listados no §6.12 continuam acessíveis; coreano com níveis de fala; recarga de áudio mantida.

> **Ajuste na implementação:**
> - A faixa da revisão abre no toque e mostra os lapsos: a seta do quadro não tem destino, e o dado existia na tela anterior.
> - As frases não têm sentido associado; o exemplo do cartão do Sentido 1 é a primeira frase da IA, só com o áudio normal (o 0,75× fica na aba "Frases").
> - Fora dos quadros, mantidos: "Formas" (inglês), a tabela de níveis de fala e um quinto selo "Fala" (coreano).
> - As abas "Frases", "Prática" e "Origem" não têm quadro. "Prática" mantém ✅ ⚠️ ❌ até a T-026 e, sem rodadas, diz "Você ainda não usou este termo na prática.".
> - Sem enriquecimento (falha), não há abas: notas e ocorrências aparecem direto.

#### T-023 — Estados do detalhe
- **O que:** em preparo (frase de contexto e esqueletos), não reconhecido ("Corrigir o texto" abre a edição), falhou, exclusão com o texto do FRD, 404.
- **Quadros:** `TermoPreparando`, `TermoNaoReconhecido`, `ExcluirTermo`. **Dependências:** T-022. **Complexidade:** Baixa.
- **Aceite:** RF-024 a RF-026, FRD §7.2.
- **Testes:** cada estado; reprocessamento de termo com conteúdo anterior continua mostrando o conteúdo; nome do idioma em coreano.

> **Ajuste na implementação:**
> - "Não reconhecido" mantém o menu "⋯" (o quadro não o tem), para não perder o "Reprocessar". O texto do aviso passou a ser o do quadro.
> - "Falhou" não tem quadro: aviso vermelho com "Reprocessar".
> - Em preparo, a faixa da revisão, a fusão pendente e os avisos continuam aparecendo quando existem.
> - Em preparo e em "Não reconhecido", as notas, as ocorrências (com editar e excluir) e as frases da prática aparecem abaixo do conteúdo do quadro, para não ficarem inacessíveis (§6.12); em preparo, a primeira frase de contexto se repete. Em "Não reconhecido", a faixa da revisão e os avisos também continuam quando existem.
> - A folha de exclusão no rodapé (`ConfirmDialog sheet`) vale só para excluir o termo; no desktop fica centralizada.

#### T-024 — Captura
- **O que:** abas no celular com os dois painéis montados (o texto não se perde ao trocar), "Mais detalhes" recolhido no celular e aberto no desktop, `?term`, redirecionamentos do §6.7. Erro num campo recolhido abre o bloco.
- **Quadros:** `Capturar`, `DesktopCapturar`. **Dependências:** T-014. **Complexidade:** Média.
- **Aceite:** RF-018, FRD §7.1.
- **Testes:** abas; texto preservado; `?term` preenche e não salva; redirecionamentos nos dois layouts; sem link da I-11; IME mantido.

> **Ajuste na implementação:** como no quadro, o voltar do celular é o "✕" (`PageHeader close`, rótulo "Fechar", título de 20 px), em vez da seta do §6.7. A barra inferior continua na captura (o quadro não a mostra; o §6.7 marca o "+" como item atual), o botão fixo fica acima dela e os avisos sobem também acima do botão. O link "Escreva em português" não aparece (I-11). Os redirecionamentos valem na navegação (`beforeLoad`): redimensionar a janela não troca de rota nem apaga o texto. Rótulos passaram aos dos quadros ("Frase em que apareceu", "Link da fonte", "Minuto", "Salvar termo").

#### T-025 — Importação
- **O que:** §6.9; duas colunas no desktop; erro de linhas abaixo do campo; "Importar *N* termos".
- **Quadros:** `Importar`, `ImportarErro`, `DesktopImportar`. **Dependências:** T-024. **Complexidade:** Média.
- **Aceite:** RF-019, FRD §7.2.
- **Testes:** com temporizador falso: um pedido depois de 500 ms; resposta antiga ignorada; importar bloqueado enquanto a prévia não corresponde; 1.000 linhas passa e 1.001 não pede; linhas em branco não contam; falha mantém o texto; celular só pelo botão.

> **Ajuste na implementação:** a prévia é uma query cuja chave é o corpo do pedido (no lugar do par `AbortController` e `seq` do §6.9, com o mesmo efeito). "Importar *N* termos" conta os novos, como no quadro `DesktopImportar`; só com termos existentes, o botão diz "Importar". Fora dos quadros: "repetido no lote" continua na linha; "Origem: …" só aparece quando o link salvo difere do digitado (o minuto é descartado) e substitui a explicação fixa sob o campo; as linhas perderam o número; no celular, que não tem quadro de prévia, ela aparece abaixo dos campos e o botão fixo passa a "Importar"; o resumo depois de importar ficou como estava.

#### T-026 — Prática e avaliação
- **O que:** cartões dos termos com ícones, campo maior, avisos, "Sortear outros", resumo "*X*/*Y* termos bem usados", selos com ícone, duas colunas no desktop. Remove `VERDICT_MARKS`.
- **Quadros:** `Praticar`, `PraticarErro`, `PraticarVazio`, `AvaliacaoPratica`, `DesktopPraticar`, `DesktopAvaliacao`. **Dependências:** T-014. **Complexidade:** Média.
- **Aceite:** RF-020, RF-026; critério 11 (prática).
- **Testes:** X/Y; selos por texto; frase mantida em limite, 503 e rede; os fluxos de `PracticeScreen.test.tsx` mantidos.
- **Ajuste na implementação:** o campo de envio não tem "Gravar" (quadros `Praticar`, `PraticarErro`, `DesktopPraticar`): a gravação pertence a uma tentativa avaliada, e a regra da prática não muda; "Enviar" ocupa a largura toda e "Gravar e comparar" fica na avaliação. A avaliação é uma vista da própria rota, sem o formulário: a seta volta ao texto para reenviar na mesma rodada, e "Ver avaliação" (fora dos quadros) a reabre. No celular, a barra inferior continua na avaliação e "Praticar de novo" fica acima dela. O comentário sobre a naturalidade entra no resumo, como no quadro `Rodada`. O idioma do campo e do texto de ajuda segue o curso ativo ("Escreva em coreano…"). Carregamento e falha do sorteio, sem quadro, usam o esqueleto e o `ErrorState`. A seção "Frases que você escreveu" do detalhe do termo passou a usar os mesmos selos.
- **Decisão do usuário (2026-12-22), diferente dos quadros:** o resumo fica amarelo quando menos da metade dos termos foi bem usada (o quadro só mostra o verde), e `PraticarVazio` ganhou o link "Histórico", para as frases salvas continuarem acessíveis sem termos elegíveis.

#### T-027 — Histórico e rodada
- **O que:** selo de naturalidade, data relativa ("Hoje", "Ontem"), abas de tentativa, menu "⋯".
- **Quadros:** `Historico`, `HistoricoVazio`, `Rodada`. **Dependências:** T-026. **Complexidade:** Baixa.
- **Aceite:** RF-021.
- **Testes:** última tentativa aberta; trocar de aba; áudio pendente só da tentativa visível; exclusão com a confirmação atual; paginação mantida.
- **Ajuste na implementação:** histórico e rodada seguem `DesktopHistorico` e `DesktopRodada` no desktop (título "Histórico da prática"; rodada em duas colunas, com a data na linha do título e as abas ao lado dos termos). A paginação mostra "1 de 3", como no quadro. A data da tentativa só aparece no título do cartão quando difere do dia da rodada. "Rodada não encontrada", sem quadro, usa o `EmptyState`.
- **Correção (2026-12-22):** `Rodada` e `DesktopRodada` punham "Ouvir sua gravação" em "Sua frase", mas a gravação é a leitura da versão sugerida (RF-012 da E5). Nos quadros e no app, o botão passou para "Versão sugerida", ao lado do áudio da IA.

#### T-028 — Configurações
- **O que:** §6.10. "Sair" e e-mail no bloco "Conta".
- **Quadros:** `Configuracoes`, `DesktopConfiguracoes`. **Dependências:** T-014. **Complexidade:** Alta.
- **Aceite:** RF-022, RF-023.
- **Testes:** barra aparece e some ao voltar ao valor original; descartar; salvar; erro local e 422 em "Avançado" abre o bloco; navegação bloqueada e confirmada; troca de idioma e "Sair" com pendências; `#ai`.

> **Ajuste na implementação:** "Avançado" é recolhível também no desktop, como no quadro, só que começa aberto. A barra fica fixa acima da navegação no celular e `sticky` no rodapé no desktop, para continuar visível (RF-023). "Conta" aparece também durante o carregamento e na falha, para o "Sair" não sumir. Adicionar ou trocar de idioma pede a mesma confirmação. O "Ver limite" não existia na lista de termos e entrou aqui. O `Switch` passou ao desenho do quadro (48×28), com o token `--switch-off` (`#A9A4C4`). Saiu o texto "Toca quando a frente do cartão aparece na revisão", que o quadro não tem.

#### T-029 — Varredura final
- **O que:** procurar sobras (`Carregando…` visível, `Tentar novamente`, `Vocabulary Builder` na interface, cores fixas do Tailwind como `red-500`, emoji de veredito, componentes sem uso); foco visível; textos longos com quebra ou reticências; falha ao carregar em cada rota.
- **Dependências:** T-015 a T-028. **Complexidade:** Média.
- **Aceite:** RN-009; critérios 1 e 11.
- **Testes:** um teste parametrizado por rota com erro 500, que espera `ErrorState` e a navegação presente.

> **Ajuste na implementação:** o teste (`src/route-errors.test.tsx`) não cobre `/capture` e `/import`, que não carregam nada ao abrir. Sobras removidas: `HealthStatus` (sem rota desde a T-017) com o `ui/card` e o mock de `/health`. "Carregando…" do botão "Carregar mais" saiu (o botão fica desabilitado). Palavras longas quebram por `break-words` no `body`; a conferência visual dos textos longos fica na T-030.

> **Ajuste pós-revisão (sessão 14):** para o critério 11, o `queryClient` usa `networkMode: "always"` (o padrão pausa as queries e mutações sem rede) e mantém `refetchOnReconnect`; o usuário autenticado fica em cache sem expirar. O teste das rotas ganhou o caso sem rede. Em Configurações, o que é editado durante o salvamento é mantido.

#### T-030 — Conferência visual, documentação e PR 2 (manual)
- Capturas de todas as telas em 360, 1024 e 1280 px, em inglês e coreano (Chromium do Playwright já existe na máquina; script fora do repositório), verificando `scrollWidth <= clientWidth`; comparação com os quadros junto com o usuário.
- Atualizar overview, plano de entregas, `docs/redesign/*`, spec (fontes, largura do layout) e README. Abrir o PR 2 com aprovação.
- **Dependências:** T-029.

> **Resultado (2026-12-22):** 35 cenários de tela verificados em 360, 1024 e 1280 px, em inglês e coreano, com dados simulados. Um defeito: o Início sem termos passava 42 px da largura em 1024 px; corrigido em `FirstSteps`, onde o título e os botões agora quebram de linha. A documentação ficou num PR de encerramento, depois do PR 2.

#### T-031 — Deploy e validação (operacional, com o usuário)
- Os 13 critérios de aceite em produção, no Android e no desktop.
- Aceitar "Atualizar" no app instalado; acompanhar nome e ícone (§6.11).
- Voltar atrás, se preciso: imagem anterior; o PR 2 não tem migração.

> **Resultado (2026-12-22):** em produção (PRs #39 e #40). O usuário não viu problemas no Android e segue testando no uso diário; os 13 critérios não foram percorridos um a um.

### 7.5 Testes de frontend que mudam

A suíte tem cerca de 800 consultas por texto ou papel. Regra: a sessão que refaz a tela atualiza os testes dela, **preservando o que cada caso verifica**. Caso só é removido quando o FRD removeu o comportamento.

| Hoje | Passa a ser | Tarefa |
|---|---|---|
| link "Revisar · 23" para `/` | "Revisar", para `/review`, contagem no desktop | T-014 |
| link "Capturar termo", oculto em `/capture` | "Adicionar termo", sempre na navegação | T-014 |
| botão "Começar", título "Revisar" em `/` | "Revisar · *N* cartões", título do Início | T-017 |
| toque em "ver o verso" | botão "Mostrar resposta" | T-015 |
| legenda das notas na tela | diálogo do menu "⋯" | T-015 |
| "Sessão concluída", "Voltar para Revisar" | ofensiva no título, "Voltar ao início" | T-018 |
| `combobox` de status e domínio | botões com `aria-pressed` | T-020 |
| "Processando"; "Reprocessar com falha (*N*)" | "Na fila"/"Preparando…"; aviso com "Tentar de novo" | T-020 |
| "Mostrar tradução" (3 casos) | removidos; um caso confirma a tradução visível | T-022 |
| botões Editar/Excluir soltos | itens de menu (`menuitem`) | T-022, T-027 |
| todas as tentativas em `article` | abas (`tab`, `tabpanel`) | T-027 |
| "Trocar", "Ver significados", "Sortear de novo" | mesmos nomes acessíveis nos ícones; "Sortear outros" | T-026 |
| ✅ ⚠️ ❌ com `role="img"` | selo com texto | T-026 |
| "Salvar" sempre visível | só na barra de alterações | T-028 |
| "Carregando…", "Tentar novamente" | `status` do esqueleto, "Tentar de novo" | cada tela |

### 7.6 Grafo de dependências

```
T-001 ─┬─ T-003 ── T-004 ─┐
T-002 ─┴─ T-005 ──────────┼─ T-007 ── T-008 ── T-009 ─┬─ T-010 ─┬─ T-012
T-006 ────────────────────┘                           └─ T-011 ─┤
                                                       T-013 ── T-014
T-014 ─┬─ T-015 ─┬─ T-016
       │         └─ T-018
       ├─ T-017, T-019
       ├─ T-020 ── T-021
       ├─ T-022 ── T-023
       ├─ T-024 ── T-025
       ├─ T-026 ── T-027
       └─ T-028
todas ── T-029 ── T-030 ── T-031
```

## 8. Matriz de Rastreabilidade

### 8.1 Requisitos

| Requisito | Tarefas | Requisito | Tarefas |
|---|---|---|---|
| RF-001 | T-009, T-010 | RF-019 | T-025 |
| RF-002, RF-003 | T-014 (contagem: T-004) | RF-020 | T-026 |
| RF-004 | T-014, T-015 | RF-021 | T-027 |
| RF-005 | T-012 | RF-022, RF-023 | T-028 |
| RF-006, RF-007 | T-004, T-006, T-017 | RF-024 | T-011, T-017, T-018, T-020, T-026, T-027 |
| RF-008 | T-001, T-005, T-013 | RF-025, RF-026 | T-011, T-029 e cada tela |
| RF-009 | T-005, T-019 | RN-001 | T-003 |
| RF-010 | T-004, T-018 | RN-002, RN-008 | T-001 |
| RF-011, RF-012 | T-015 | RN-003 | T-004, T-005 |
| RF-013 | T-016 | RN-004 | T-002, T-003 |
| RF-014 | T-006, T-020, T-021 | RN-005 | T-001, T-003, T-004 |
| RF-015 | T-006, T-020 | RN-006 | T-004, T-018 |
| RF-016 | T-006 | RN-007 | T-006, T-017 |
| RF-017 | T-022, T-023 | RN-009 | T-009, T-013, T-016, T-019, T-029 |
| RF-018 | T-024 | | |

### 8.2 Critérios de aceite

1: T-029, T-030 · 2: T-003 · 3: T-004, T-005 · 4: T-001 · 5: T-003 · 6 e 7: T-001, T-004 · 8: T-006 · 9: T-002, T-008 · 10: T-017 · 11: T-026, T-029 · 12: T-012 · 13: T-004, T-015.

### 8.3 Edge cases

| Cenário do FRD | Tratamento |
|---|---|
| Estados vazios (§7.1) | T-017, T-018, T-020, T-026, T-027 |
| Falha ao carregar; só no progresso | T-011, T-029; T-017 |
| Login recusado; tentativas demais | T-012 |
| Em preparo; não reconhecido; exclusão | T-023 |
| Termos com falha; limite de IA na lista | T-020 |
| Limite, falha, poucos termos e microfone na prática | T-026 |
| Falha ao gerar áudio | T-016, T-022, T-026 |
| Lista acima do limite; falha e troca de texto na prévia | T-025 |
| Sessão atravessa a meia-noite; outro fuso | T-003, T-005 (`Clock` e `today` do servidor) |
| App aberto de um dia para o outro; dois aparelhos | §5.3; T-003 (soma simultânea) |
| Idioma novo com ofensiva em andamento | T-017 |
| Dia sem cartões | T-017, T-018 (oferecem a prática) |
| Tradução ou termo longo | T-020 a T-022, T-029 |

### 8.4 Autovalidação

- Todo RF, RN, critério e edge case tem tarefa; toda tarefa não operacional está em uma sessão, sem dependência de sessão posterior.
- 15 sessões para 29 tarefas não operacionais; no máximo uma Alta por sessão.
- Lacunas do FRD resolvidas com o usuário: D6, D9 e D10, registradas no FRD 1.1 e na identidade.

## 9. Riscos e Pontos de Atenção

| # | Risco | Tratamento |
|---|---|---|
| R1 | Notas gravadas pela API antiga nos segundos entre a migração e a troca do container não entram em `study_days`. | T-008 compara com a consulta do §2.3 e corrige à mão. São dois usuários e poucos segundos. |
| R2 | Dias cujos registros já foram excluídos não voltam. | Premissa do FRD §9.1. O PR 1 cedo reduz a perda. |
| R3 | Excluir um termo revisado hoje tira as respostas dele da meta e da % do dia (os logs somem). A ofensiva não muda. | Aceito: RN-004 protege só o dia. |
| R4 | Aumentar o limite diário depois de usar extras não libera novos no mesmo dia (D6). | Aceito; volta ao normal no dia seguinte. |
| R5 | A nota em "Continuar revisando" faz mais três consultas. | Só com `extend`. Conferir `server_ms` em `review_graded` (hoje até 80 ms; meta 300 ms). |
| R6 | Primeira tela em coreano baixa recortes de fonte e troca a letra depois. | `swap` e cache `immutable`. Sem rede, cai na Noto do Android. |
| R7 | O PR 2 é grande. | Só frontend, um commit por sessão, sem migração. |
| R8 | Os agentes podem não ter acesso ao canvas. | Textos, medidas e regras estão aqui; a comparação visual fica na T-030. |
| R9 | `feat/redesign` será mesclada por squash: continuar nela repetiria os commits. | O PR 2 sai de uma branch nova. |

## 10. Fora do Escopo Técnico

- Modo escuro, mascote, degradê no ícone, I-11, I-12, I-13 e o restante da F-12.
- Congelar ofensiva, lembretes, detalhe do dia e meta configurável.
- Uso offline e cache de `/api/*` no service worker.
- Mudar agendamento, enriquecimento, exercícios ou prompts, fora a D6.
- Renomear repositório, pacotes, banco, domínio ou imagens; o título da API em `app/main.py` também fica.
- Testes E2E no CI.
