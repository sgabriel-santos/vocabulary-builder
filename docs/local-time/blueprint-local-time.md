# Blueprint Técnico — Horário local

> Implementa o [FRD](frd-local-time.md) (F-26, item 6 do Ciclo 1). Decisão de arquitetura: [ADR 0022](../adr/0022-account-time-zone.md). Branch `feat/F-26-local-time`, criada a partir de `docs/F-26-local-time`; PR único.

## 1. Contexto

### 1.1 Resumo

Cada conta passa a ter o seu fuso, informado pelo aparelho. Dia estudado, ofensiva, limites diários, vencimentos e lembretes seguem esse fuso, no lugar do de Brasília. Gasto com IA, franquia de áudio e novas tentativas automáticas continuam em Brasília.

### 1.2 Arquitetura relevante

- **Backend** (`backend/app/`): `domain/` (regras puras), `application/` (casos de uso, `AsyncSession` direto), `api/v1/`, `workers/`, `cli/`. Python 3.14, SQLAlchemy 2.0 async, Pydantic v2, mypy strict, Ruff. `tzdata` já é dependência.
- **Hoje:** `BUSINESS_TZ` e `day_start_utc(now)` em `domain/enrichment.py`; `business_date(now)` em `domain/review.py`.

| Quem usa | Função atual | Destino |
|---|---|---|
| `enrichment/budget.py`, `audio/process.py` (gasto), `domain/audio.py` (mês da franquia), `exercises/reconcile.py`, `translations/reconcile.py` | `day_start_utc`, `BUSINESS_TZ` | **Não muda** (RN-007) |
| `review/session.py` (`day_counters`) | `day_start_utc` | `review_logs.study_day` |
| `domain/review.py` (`tomorrow_forecast`, `_queues`), `review/cards.py` (`card_due_in_days`) | `business_date` | `local_date` com o fuso da conta |
| `progress/record.py`, `progress/view.py` | `business_date` | dia recebido pronto; `local_date` |
| `domain/reminders.py`, `reminders/{state,preferences,dispatch,diagnostics}.py`, `cli/__main__.py` | `business_date`, `BUSINESS_TZ` | `local_date` com o fuso da conta |

- **Sessão de login:** `resolve_session` lê `User` em cada requisição e devolve `AuthenticatedUser(id, email)`, que os routers recebem como `CurrentUser`.
- **Frontend:** `ReminderSync`, montado em `_authenticated.tsx`, já roda ao abrir o app e em `visibilitychange`. `features/reminders/device.ts` tem `isPhoneOrTablet()`, hoje privada. `RemindersSection.tsx` recebe os dados por props de `SettingsForm.tsx`, que já lê `GET /reminders`. As consultas usam as chaves `["get", "<rota>"]`.

### 1.3 Decisões técnicas

| # | Decisão | Motivo |
|---|---|---|
| D1 | `users.time_zone` nulo = Brasília | A linha sempre existe e já é lida em toda requisição; excluir a conta apaga o dado (RN-009) |
| D2 | Funções novas com o fuso obrigatório; `business_date` deixa de existir | O mypy aponta todo uso esquecido |
| D3 | `day_start_utc` não muda de nome nem de assinatura | RN-007 fica garantida por não tocar nesses arquivos |
| D4 | `review_logs.study_day` gravado; contadores e desfazer usam o valor gravado | RN-003 e RN-004. Pelo instante, uma troca para oeste tiraria do dia repetido as notas dadas entre as duas meias-noites |
| D5 | O modelo não declara o `server_default` de `study_day`, só a migração | Pelo ORM, esquecer o campo dá erro de `NOT NULL`. O padrão do banco serve à imagem anterior, num rollback ou durante o deploy |
| D6 | `users.time_zone_changed_at`, só quando o fuso **efetivo** muda | De nulo para São Paulo nada muda na prática, e não pode custar o aviso do dia |
| D7 | O app envia o fuso sempre que abre ou volta; o servidor compara | O app pode ter em memória um fuso que outro celular já trocou; "vale o último que abriu" (RN-002) exige a comparação no servidor. Para o usuário, o efeito é o da RF-001 |
| D8 | Fuso desconhecido responde 200 com o fuso da conta | FRD §7: ignorado, sem mensagem de erro |
| D9 | `time_zone` em `GET /reminders`, não em `/auth/me` | A linha fica nesse bloco, e `/auth/me` tem cache permanente no app |
| D10 | Nome do fuso pelo `Intl` do navegador, sem "Padrão" | Cobre quase todos os fusos sem lista para manter, e usa o nome habitual (Belém e Recife: "Brasília") |
| D11 | Datas de registros (rodadas, capturas) seguem no fuso do navegador | Fora da RF-002, e já mostram a hora local |

## 2. Modelos de Dados

Migração `0016_account_time_zone.py` (revises `0015`).

### 2.1 `users` (`User`)

| Coluna | Tipo | Nulo | Padrão | Origem |
|---|---|---|---|---|
| `time_zone` | `String(64)` | sim | | RN-001; nulo = Brasília |
| `time_zone_changed_at` | `timestamptz` | sim | | RN-006; última troca do fuso efetivo |

### 2.2 `review_logs` (`ReviewLog`)

| Coluna | Tipo | Nulo | Padrão no banco | Origem |
|---|---|---|---|---|
| `study_day` | `date` | não | `(now() AT TIME ZONE 'America/Sao_Paulo')::date` | RN-003, RN-004; dia em que a nota foi contada |

Passos do `upgrade`, nesta ordem:

1. criar `study_day` nula;
2. `UPDATE review_logs SET study_day = (reviewed_at AT TIME ZONE 'America/Sao_Paulo')::date`;
3. `SET NOT NULL` e o `SET DEFAULT` acima;
4. trocar o índice `ix_review_logs_user_id_reviewed_at` por `ix_review_logs_user_id_study_day` (`user_id, study_day`): só os contadores usavam o primeiro;
5. criar as duas colunas de `users`.

O `downgrade` desfaz tudo. No modelo, `study_day: Mapped[date]` sem padrão, com um comentário do motivo (D5).

`study_days.day` e `reminder_slots.day` não mudam: só os comentários do código passam de "dia de Brasília" para "dia da conta".

## 3. Componentes e Módulos

| Arquivo | Mudança | Atende |
|---|---|---|
| `domain/time_zones.py` (novo) | `DEFAULT_TIME_ZONE`, `DeviceKind`, `is_known_time_zone`, `resolve_time_zone`, `accepts_report`, `local_date`, `local_day_start` | RN-001, RN-002 |
| `application/time_zone.py` (novo) | `report_time_zone` | RF-001, RN-002, RN-006 |
| `application/auth/{dto,resolve_session,create_user}.py` | `AuthenticatedUser.time_zone: ZoneInfo` | RN-001 |
| `domain/review.py` | `tz` em `tomorrow_forecast`, `_queues`, `_pick_next`, `goal_queue_ids`, `day_goal`, `plan_session`; sai `business_date` | RF-002 |
| `application/review/{session,grade,undo,cards,suspend}.py` | `tz`; contadores por `study_day`; gravar e usar `study_day` | RF-002, RN-004 |
| `application/progress/{record,view}.py` | `record_activity` e `release_activity` recebem `day: date`; `get_progress` recebe `tz` | RF-002, RN-004 |
| `application/practice/submit.py` | `tz`; dia da atividade | RF-002 |
| `application/terms/{list_terms,get_term,update_term}.py`, `application/enrichment/{edit,merge,reprocess}.py` | `tz` repassado até `card_due_in_days` | RF-002 |
| `application/languages/overview.py` | `tz` em `goal_remaining` | RF-002 |
| `domain/reminders.py`, `application/reminders/*`, `cli/__main__.py` | Fuso e data da troca em `ReminderSchedule` | RF-003, RN-005, RN-006 |
| `api/v1/time_zone.py`, `schemas/time_zone.py` (novos), `api/v1/router.py` | `PUT /time-zone` | RF-001 |
| `api/v1/schemas/reminders.py` | `time_zone` na resposta | RF-004 |
| `features/time-zone/TimeZoneSync.tsx` (novo) | Informar o fuso e atualizar as telas | RF-001, RF-005 |
| `features/time-zone/time-zone-label.ts` (novo) | Texto da linha | RN-008 |
| `features/reminders/device.ts` | Exportar `isPhoneOrTablet` | RN-002 |
| `features/settings/{RemindersSection,SettingsForm}.tsx` | Linha do fuso | RF-004 |

## 4. Interfaces

### 4.1 `PUT /api/v1/time-zone`

Exige sessão; `Origin` conferido como nas demais escritas.

| | Conteúdo |
|---|---|
| Entrada | `{"time_zone": str, "device": "phone" \| "computer"}`; `time_zone` com 1 a 64 caracteres; tablet conta como `phone` |
| 200 | `{"time_zone": str, "changed": bool}`: fuso efetivo da conta (`America/Sao_Paulo` se nulo) e se o fuso efetivo mudou nesta chamada |
| 401 | Sem sessão |
| 422 | Corpo malformado (campo ausente, tamanho, `device` fora dos valores). Região desconhecida **não** é 422: responde 200 com `changed: false` |

### 4.2 `GET /api/v1/reminders` e as outras rotas que devolvem `RemindersResponse`

Ganham `time_zone: str`, o fuso efetivo. As outras rotas não mudam de contrato; só o significado de "hoje", `due_in_days`, `today` e dos contadores.

### 4.3 Tela: seção Lembretes

Mockup aprovado: proposta A, quadros `LembretesFuso` (fileira A) e `DesktopLembretesFusoA` do canvas "Mockups do Nexo".

```
Horário                                  [19:00 v]
Horário do Amazonas
Com a ofensiva em risco, mais um aviso às 21h30.
```

- A linha entra logo abaixo de "Horário", com a classe do texto da ofensiva (`text-muted-foreground text-[0.8125rem] leading-[1.4]`), no mesmo bloco `gap-0.5`.
- Só aparece com os lembretes ligados no formulário, porque fica no bloco do horário. A partir das 20h, a linha da ofensiva some e a do fuso continua.
- `id="reminder-time-zone"`, incluído no `aria-describedby` do seletor, antes de `reminder-time-help`.
- Mostra o fuso **da conta**, também no computador.

### 4.4 CLI `send-test-push`

`Agora em Brasília: 19:40` passa a `Agora no fuso da conta (America/Manaus): 18:40`; "Ligado ou alterado em" usa o mesmo fuso.

## 5. Gestão de Estado

| `users.time_zone` | Evento | Guarda | Resultado |
|---|---|---|---|
| nulo | região informada | conhecida | grava; `changed` se diferente de `America/Sao_Paulo` |
| X | celular informa Y | conhecida, Y ≠ X | grava Y; `changed: true` |
| X | computador informa Y | | sem mudança |
| qualquer | mesma região ou desconhecida | | sem mudança |

Nenhum caminho volta para nulo.

**Concorrência:** a linha de `users` é travada com `with_for_update(key_share=True)` (`FOR NO KEY UPDATE`) e `populate_existing`. Um `FOR UPDATE` comum esperaria qualquer inserção da conta em andamento, por causa das chaves estrangeiras. Uma requisição já iniciada termina com o fuso que leu; a nota e o `study_day` dela usam o mesmo valor, então nada diverge.

**No app:** `TimeZoneSync` guarda numa `ref` o último `time_zone` recebido, para notar também a troca feita por outro aparelho.

## 6. Lógica de Negócio

### 6.1 `domain/time_zones.py`

```python
DEFAULT_TIME_ZONE = BUSINESS_TZ          # America/Sao_Paulo
TIME_ZONE_MAX = 64

class DeviceKind(StrEnum):
    PHONE = "phone"; COMPUTER = "computer"

@cache
def _known() -> frozenset[str]:
    # `localtime` depende da máquina; `Factory` não é uma região.
    return frozenset(available_timezones() - {"localtime", "Factory"})

def is_known_time_zone(name: str) -> bool: return name in _known()

def resolve_time_zone(name: str | None) -> ZoneInfo:
    # Região que o tzdata deixou de ter não pode derrubar a conta.
    return ZoneInfo(name) if name is not None and is_known_time_zone(name) else DEFAULT_TIME_ZONE

def accepts_report(current: str | None, reported: str, device: DeviceKind) -> bool:   # RN-002
    if not is_known_time_zone(reported) or reported == current: return False
    return current is None or device is DeviceKind.PHONE

def local_date(moment: datetime, tz: ZoneInfo) -> date:
    if moment.tzinfo is None: raise ValueError(...)
    return moment.astimezone(tz).date()

def local_day_start(day: date, tz: ZoneInfo) -> datetime:
    return datetime.combine(day, time.min, tzinfo=tz).astimezone(UTC)
```

`is_known_time_zone` compara com o conjunto e nunca passa o texto recebido a `ZoneInfo`, que o trataria como caminho de arquivo. Meia-noite inexistente (Santiago) ou repetida (Havana) já sai certa com o `fold` padrão: o primeiro instante do dia.

### 6.2 `report_time_zone(db, user_id, now, *, reported, device) -> TimeZoneReport`

```
user = SELECT users WHERE id FOR NO KEY UPDATE
if not accepts_report(user.time_zone, reported, device):
    commit; return (resolve(user.time_zone).key, changed=False)
before = resolve(user.time_zone)
user.time_zone = reported
changed = reported != before.key
if changed: user.time_zone_changed_at = now
commit; return (reported, changed)
```

Sem log do fuso junto da conta: é um dado pessoal, ainda que grosseiro.

### 6.3 Dia da nota (RN-003, RN-004)

```
grade_card:   day = local_date(now, tz)
              ReviewLog(..., study_day=day); record_activity(db, user_id, day)
undo_review:  release_activity(db, user_id, log.study_day)
submit:       record_activity(db, user_id, local_date(now, tz))     # now = instante da gravação
day_counters(db, user_id, today, language):  WHERE study_day = today   # no lugar de reviewed_at >= início do dia
```

`today` é sempre `local_date(now, tz)`. Exemplo, com a conta passando de Brasília para Manaus à 0h30 de domingo (23h30 de sábado em Manaus): as notas de sábado seguem nos contadores de sábado; a da 0h10, gravada no domingo, só conta quando o domingo chegar.

### 6.4 Vencimentos (RF-002)

`card_due_in_days`, `_queues` e `tomorrow_forecast` trocam `business_date(x)` por `local_date(x, tz)`. `due_at` é um instante e não é recalculado: passa a ser lido no fuso novo. Os passos de minutos e o agendamento do FSRS não dependem do fuso.

### 6.5 Lembretes (RF-003, RN-005, RN-006)

`ReminderSchedule` ganha `time_zone: ZoneInfo` e `time_zone_changed_at: datetime | None`. `_load_schedules` faz `join` com `users`, também na releitura de `_process`.

```python
def _at(day, moment, tz) -> datetime:
    # Em UTC: soma e comparação entre datas do mesmo fuso ignoram o horário de verão.
    return datetime.combine(day, moment, tzinfo=tz).astimezone(UTC)

def due_slots(prefs, now):
    today = local_date(now, prefs.time_zone)
    reminder_at, streak_at = _at(today, prefs.reminder_time, tz), _at(today, STREAK_TIME, tz)
    def armed(since, at):   # ativar, mudar o horário ou trocar o fuso não dispara o que já passou
        return since <= at and (changed_at is None or changed_at <= at)
    REMINDER se armed(prefs.schedule_updated_at, reminder_at) e reminder_at <= now < min(reminder_at + TOLERANCE, streak_at)
    STREAK   se armed(prefs.activated_at, streak_at)          e streak_at   <= now < streak_at + TOLERANCE
```

- `validity(slot, kind, today, tz)`: fim do dia ou 21h30 no fuso da conta.
- `offer_for(..., tz)`: diferença em dias no fuso da conta.
- `load_account_state`: `today`, `first_term_day` e `activated_day` com `prefs.time_zone`; `goal_remaining` recebe o mesmo fuso.
- `get_reminders`: `next_reminder` compara a hora local; a resposta leva `time_zone`.
- O horário escolhido não é alterado (RN-005).

Exemplos:

| Situação | Resultado |
|---|---|
| Lembrete das 19h já enviado; a conta vai de Brasília a Manaus às 19h10 (18h10) | Às 19h de Manaus a linha do dia já existe: nada sai |
| Manaus → Brasília às 21h (22h em Brasília), ofensiva em risco | As 21h30 já passaram: nada sai hoje |
| Manaus → Brasília às 17h (18h), lembrete às 19h | Sai às 19h de Brasília |
| Nulo → `America/Sao_Paulo` às 19h00 | O fuso efetivo não mudou: o aviso sai |

### 6.6 `TimeZoneSync`

Componente sem interface, ao lado de `ReminderSync`, também montado sem chave VAPID.

```
efeito por userId:
  report():
    se já há um envio em curso, ou a página não está visível: sair
    zone = Intl.DateTimeFormat().resolvedOptions().timeZone; vazio: sair
    PUT /time-zone {zone, device: isPhoneOrTablet() ? "phone" : "computer"}, com AbortSignal
    se changed, ou (last !== null e last !== resposta.time_zone): refreshDay()
    last = resposta.time_zone
    erro: ignorar (a próxima abertura tenta de novo)
  report(); document "visibilitychange" -> report
  limpeza: abortar o envio, retirar o ouvinte, last = null

refreshDay():
  invalidar PROGRESS_KEY, CALENDAR_KEY, LIST_KEY, TERM_DETAILS_KEY, lembretes, idiomas
  invalidar SESSION_KEY com refetchType: "none" se a rota atual é /review; senão, normal
```

Na revisão, buscar a sessão de novo poderia trocar o cartão na tela. Marcá-la como desatualizada basta: a próxima nota já devolve a sessão calculada no fuso novo, e o Início busca ao abrir.

> **Nota (sessão 4):** o `refetchType: "none"` só evita a busca da própria invalidação. Por isso `useReviewSession` também desliga a busca por foco e por reconexão enquanto há um cartão na tela; isso vale para qualquer volta ao app durante a revisão, não só na troca de fuso. Sem cartão (fim da sessão, fila vazia, erro), a busca continua.

### 6.7 `timeZoneLabel(zone, now = new Date()): string | null` (RN-008)

1. Ler a parte `timeZoneName` de `Intl.DateTimeFormat("pt-BR", {timeZone: zone, timeZoneName: "longGeneric"}).formatToParts(now)` e tirar " Padrão". O nome já vem com "Horário".
2. Sem nome, o `Intl` devolve a diferença ("GMT-04:00"): trocar "GMT" por "Horário UTC", "-" por "−", e tirar o zero à esquerda e os minutos zerados; "+00:00" some.
3. Região que o navegador não conhece (`RangeError`) → `null`, e a linha não aparece.

| Região | `Intl` | Tela |
|---|---|---|
| `America/Manaus`, `America/Cuiaba` | Horário Padrão do Amazonas | Horário do Amazonas |
| `America/Sao_Paulo`, `America/Belem` | Horário Padrão de Brasília | Horário de Brasília |
| `America/Rio_Branco` | Horário Padrão do Acre | Horário do Acre |
| `Asia/Seoul` | Horário Padrão da Coreia | Horário da Coreia |
| `America/New_York` | Horário do Leste | Horário do Leste |
| `Etc/GMT+4` | GMT-04:00 | Horário UTC−4 |
| `UTC` | GMT+00:00 | Horário UTC |

## 7. Tarefas de Implementação

### 7.1 Sessões de desenvolvimento

| Sessão | Tarefas | Entrega | Leitura inicial | Modo |
|---|---|---|---|---|
| 1 | T-001, T-002 | Colunas, regras do fuso e fuso da conta em cada requisição; nada muda para o usuário | §1.2, §1.3, §2, §5, §6.1, §6.2; `domain/enrichment.py` (fim), `models/{user,review_log}.py`, `application/auth/`, migrações `0011` e `0015`, `test_migrations.py` | autônoma |
| 2 | T-003 | Revisão, progresso, prática e termos no dia da conta | §1.2, §6.3, §6.4; `application/{review,progress}/`, `domain/review.py`, `practice/submit.py`, `terms/get_term.py` e quem o chama | autônoma |
| 3 | T-004, T-005 | Lembretes no fuso da conta; contrato da API e client | §4.1, §4.2, §4.4, §6.2, §6.5; `domain/reminders.py`, `application/reminders/`, `api/v1/reminders.py`, `cli/__main__.py`, `test_isolation.py` | autônoma |
| 4 | T-006, T-007, T-008 | App informa o fuso, atualiza as telas e mostra a linha; documentação | §4.3, §6.6, §6.7; `ReminderSync.tsx`, `device.ts`, `RemindersSection.tsx`, `SettingsForm.tsx`, `session-query.ts`, `test/push.ts` | autônoma |
| — | T-009 | PR, deploy e validação | T-009 | operacional |

A T-003 fica sozinha por ser a mais delicada: muda as assinaturas de cerca de 15 funções.

**Execução autônoma** (blueprint commitado, branch `feat/F-26-local-time` criada, árvore limpa), num lote só:

```
/blueprint-sessions docs/local-time/blueprint-local-time.md 1 2 3 4 --fix-medium
```

O `--fix-medium` se justifica pelo risco de contar atividade no dia errado e de duplicar aviso.

**Abertura manual:**
> Implemente a sessão *N* do blueprint `docs/local-time/blueprint-local-time.md` (T-xxx) com a skill feature-development.

**Encerramento de toda sessão:** `just lint`, `just typecheck` e `just test` verdes; na 3, também `just gen-client` sem diferença pendente; na 4, `just build-frontend`; commit (no workflow, pelo agente; na manual, só depois da aprovação); desvios no corpo do commit e numa nota "Ajuste na implementação" na tarefa.

**Checagem manual (do usuário; não impede as sessões):** depois da 4, comparar a linha do fuso com o mockup, em 360 px e no desktop.

### 7.2 Fase A — Base

#### T-001 — Migração e modelos

- **O que:** §2. Atualizar `make_review_log` em `tests/factories.py` para gravar `study_day` a partir de `at` (Brasília por padrão, alterável por `overrides`), a criação de `ReviewLog` em `test_review_grade.py` e a de `grade_card`, com o dia de Brasília até a T-003.
- **Onde:** `migrations/versions/0016_account_time_zone.py`, `models/{user,review_log}.py`, `tests/factories.py`, `application/review/grade.py`.
- **Dependências:** nenhuma. **Complexidade:** Baixa.
- **Aceite:** `just migrate` sobe e desce sem erro; sem diferença entre modelos e banco; as notas antigas ficam com o dia de Brasília (RN-003).
- **Testes:** integração — `0016` com notas às 02:59 e 03:00 UTC; `INSERT` sem `study_day` (imagem anterior) grava o dia de Brasília; subir, descer e subir. Pelo ORM, `ReviewLog` sem `study_day` é recusado.

#### T-002 — Regras do fuso e fuso da conta

- **O que:** §6.1 e §6.2; `AuthenticatedUser.time_zone` preenchido por `resolve_time_zone` em `resolve_session` e `create_user`. `business_date` ainda fica.
- **Onde:** `domain/time_zones.py`, `application/time_zone.py`, `application/auth/`.
- **Dependências:** T-001. **Complexidade:** Média.
- **Aceite:** RN-001, RN-002, D6 e a tabela da §5.
- **Testes:** unit — a tabela da RN-002; regiões conhecidas (`Asia/Calcutta`, `UTC`) e recusadas (`localtime`, `Factory`, `../x`, `America`, vazio); `resolve_time_zone` com nulo e desconhecida; `local_date` às 23:30 de Manaus e sem fuso; `local_day_start` em Santiago (2026-09-06) e Havana (2026-11-01). Integração — `report_time_zone`: cada linha da §5, `time_zone_changed_at` só na troca efetiva, outra conta intacta, dois celulares ao mesmo tempo sem erro.

### 7.3 Fase B — O dia da conta

#### T-003 — Revisão, progresso, prática e termos

- **O que:** §6.3 e §6.4; `tz: ZoneInfo` obrigatório nas funções da §3, vindo de `user.time_zone` nos routers `review`, `progress`, `practice`, `terms`, `enrichment` e `languages`. `load_account_state` passa `BUSINESS_TZ` a `goal_remaining` até a T-004, e `business_date` continua só para os lembretes.
- **Dependências:** T-002. **Complexidade:** Alta.
- **Aceite:** critérios 1, 4, 5, 7 e 8 do FRD. Nenhum arquivo da primeira linha da tabela da §1.2 muda.
- **Testes:**
  - unit — `plan_session`, `day_goal` e `tomorrow_forecast` com vencimento entre as meias-noites de Brasília e de Manaus, nos dois fusos;
  - integração — `day_counters` por `study_day`: nota de hoje, de ontem e de um dia que ainda não chegou; troca para oeste com o dia repetido;
  - api — conta em Manaus: nota às 23:30 locais conta no mesmo dia, e os limites recomeçam à meia-noite de Manaus; conta sem fuso vira em Brasília; desfazer depois de trocar o fuso, nas duas direções, desconta do dia certo; progresso às 23:59 e 00:01 locais; frase avaliada na prática; `due_in_days` na lista, no detalhe e ao suspender; duas contas em fusos diferentes;
  - regressão da RN-007 — gasto do dia, trava mensal e reabertura das falhas viram à meia-noite de Brasília com a conta em `Asia/Seoul`.

#### T-004 — Lembretes no fuso da conta

- **O que:** §6.5 e §4.4; retirar `business_date`; trocar os comentários "dia de Brasília" que deixaram de valer, também em `frontend/src/features/review/format-due.ts`.
- **Onde:** `domain/{reminders,review}.py`, `application/reminders/*.py`, `cli/__main__.py`, `models/{reminder,study_day}.py`.
- **Dependências:** T-003. **Complexidade:** Média.
- **Aceite:** critérios 2, 4 e 6 do FRD; RN-005 e RN-006; `grep business_date` vazio em `backend/`; `BUSINESS_TZ` só em `domain/{enrichment,audio,time_zones}.py`, na migração não.
- **Testes:**
  - unit — `due_slots` em Manaus às 19:00 e 21:30 locais; os quatro exemplos da §6.5; ativação e mudança de horário como antes; `validity` no fim do dia local; `offer_for` contando dias no fuso; horário de verão em `America/New_York` (2026-11-01) com um único horário no dia;
  - integração — `ReminderDispatcher` com duas contas em fusos diferentes: cada uma recebe na sua hora; dia repetido não repete aviso de nenhum tipo; dia futuro já estudado não recebe; conta sem fuso em Brasília; CLI com o fuso da conta;
  - o teste de contagem de consultas do envio continua valendo.
- **Ajuste na implementação:** `get_reminders`, `record_offer` e `register_device` recebem `tz: ZoneInfo` vindo de `user.time_zone`, como as funções da T-003, e `ReminderView` já leva `time_zone`. `ReminderDiagnosis` ganhou `time_zone` para a CLI. Os testes de `business_date` viraram um caso de `local_date` em `test_time_zones.py`.

### 7.4 Fase C — Contrato

#### T-005 — API e client

- **O que:** §4.1 e §4.2; `just gen-client`; `time_zone` nas respostas simuladas de `frontend/src/test/`.
- **Onde:** `api/v1/{time_zone,router,reminders}.py`, `schemas/{time_zone,reminders}.py`, `application/reminders/preferences.py`.
- **Dependências:** T-002, T-004. **Complexidade:** Baixa.
- **Aceite:** RF-001, RN-002; critério 3; CI sem diferença no client.
- **Testes:** api — celular define e substitui; computador só define; região desconhecida responde 200 sem mudar; 65 caracteres e `device` inválido dão 422; 401; `Origin` errado dá 403; isolamento em `test_isolation.py`; `GET /reminders` com e sem fuso; mudar o fuso mantém `reminder_time`.

### 7.5 Fase D — App

#### T-006 — `TimeZoneSync`

- **O que:** §6.6; exportar `isPhoneOrTablet`; montar em `_authenticated.tsx`.
- **Dependências:** T-005. **Complexidade:** Média.
- **Aceite:** RF-001, RF-005.
- **Testes:** Vitest + MSW — envia ao montar e ao voltar; não envia oculto nem com outro envio em curso; `phone` e `computer`; `changed: true` atualiza o progresso; troca feita por outro aparelho também; sem mudança, nenhuma busca; em `/review`, o cartão e a resposta aberta continuam na tela e a sessão não é buscada; falha de rede não mostra nada e a volta seguinte tenta de novo; sair da conta aborta. Conferir que os testes que montam `_authenticated` têm a rota simulada.

#### T-007 — Linha do fuso

- **O que:** §4.3 e §6.7; `SettingsForm` passa `timeZone` de `GET /reminders`.
- **Dependências:** T-005. **Complexidade:** Baixa.
- **Aceite:** RF-004, RN-008; critério 9; igual ao mockup em 360 px e no desktop.
- **Testes:** `timeZoneLabel` — Manaus, São Paulo, Belém, Rio Branco e Seul; `Etc/GMT+4` e `UTC`; deslocamento com minutos (na função que converte o texto); região desconhecida; nenhum resultado com "Padrão". `RemindersSection` — com lembretes ligados, a partir das 20h, desligados; no computador mostra o da conta; o seletor é descrito pela linha.

### 7.6 Fase E — Documentação e produção

#### T-008 — Documentação

- **ADRs:** seção "Atualização (F-26)" nos ADRs 0016, 0020 e 0021, com link para o 0022 e, no 0020, `study_day` como origem do dia no desfazer; status no índice; linha do 0022 na tabela do `AGENTS.md`.
- **`docs/project-overview.md`:** F-26 implementada; `users`, `review_logs.study_day` e `study_days.day` no modelo; "Brasília" nas regras da revisão.
- **`docs/delivery-plan.md`:** situação do item 6.
- **FRDs anteriores:** nota de uma linha onde o dia de Brasília é definido (`spaced-repetition` RN-010, `redesign`, `reminders`), apontando para a F-26; o texto antigo fica.
- **`deploy/README.md` §11:** saída nova do `send-test-push` e como consultar o fuso de uma conta. O trecho da franquia de áudio não muda.
- **Dependências:** T-007. **Complexidade:** Baixa.
- **Ajuste na implementação:** a linha do ADR 0022 na tabela do `AGENTS.md` não foi incluída, porque a execução autônoma não altera esse arquivo. Fica para o usuário aprovar (no PR ou antes dele).

#### T-009 — Produção (operacional, do usuário)

1. Abrir o PR, fazer o merge e acompanhar o deploy. Não há secret nem variável nova. Se o SSH der tempo esgotado, repetir o deploy depois.
2. Abrir o app no Android, em Manaus, e conferir "Horário do Amazonas" nas configurações, no celular e no computador.
3. Conferir o número do horário do lembrete e ajustá-lo se compensava a diferença. A segunda usuária precisa abrir o app uma vez e fazer o mesmo.
4. Conferir o lembrete na hora local e uma nota entre 23h e meia-noite de Manaus contando no mesmo dia (critério 10).

### 7.7 Grafo de dependências

```
T-001 → T-002 → T-003 → T-004 → T-005 → T-006
                                   └──→ T-007 → T-008 → T-009
```

## 8. Matriz de Rastreabilidade

| Requisito | Tarefas |
|---|---|
| RF-001 | T-002, T-005, T-006 |
| RF-002 | T-003 |
| RF-003 | T-004 |
| RF-004 | T-005, T-007 |
| RF-005 | T-006 |
| RN-001 | T-001, T-002 |
| RN-002 | T-002, T-005, T-006 |
| RN-003 | T-001, T-003 |
| RN-004 | T-001, T-003 |
| RN-005 | T-004, T-005 |
| RN-006 | T-002, T-004 |
| RN-007 | T-003 (regressão) |
| RN-008 | T-007 |
| RN-009 | T-001, T-002 |

| Caso do FRD §7 | Tratamento |
|---|---|
| Conta que ainda não abriu a versão nova | `resolve_time_zone(None)`; T-002 a T-004 |
| Fuso ausente ou desconhecido | `accepts_report` recusa, 200 (T-005); o app não envia vazio (T-006) |
| Sem rede | Erro ignorado, nova tentativa ao voltar (T-006) |
| Troca no meio da revisão | `refetchType: "none"` (T-006); a nota usa o fuso atual (T-003) |
| Mudança para oeste | `study_day` (T-003) e chave única dos avisos (T-004) |
| Dia estudado que ainda não chegou | `summarize_streak` já ignora dias futuros; `studied_today` quando chegar (T-004) |
| Mudança para leste que pula um dia | Sem tratamento, aceito no FRD |
| Viajante que não abre o app | Sem envio, sem mudança |
| Fuso configurado à mão | Vale o que o navegador informa |
| Horário de verão | `local_day_start` e `_at` em UTC (T-002, T-004) |

## 9. Riscos e Pontos de Atenção

- **Fuso esquecido em algum caminho:** o parâmetro obrigatório vira erro do mypy. O risco que sobra é passar `BUSINESS_TZ` por engano; o aceite da T-004 confere com `grep`.
- **`study_day` diferente do dia de `record_activity`:** as duas gravações usam a mesma variável em `grade_card`, e há teste de dar e desfazer nas duas direções.
- **Rollback:** a imagem anterior roda no schema novo e volta a contar em Brasília. As notas desse período ficam com o dia de Brasília, como `study_days`.
- **Primeira detecção:** se acontecer entre 23h e meia-noite de Manaus, o sábado "volta", e as notas dadas depois das 23h já estão no domingo. É o caso previsto no FRD, uma única vez.
- **Aviso à espera de nova tentativa durante a troca:** pode sair até o fim da tolerância do horário antigo (1 hora), como já acontece ao mudar o horário. Não duplica.
- **Voltar ao app depois de 30 s** já busca a sessão de revisão hoje, pelo padrão do TanStack Query, e isso não muda. A F-26 só não acrescenta outra busca.
- **Nome do fuso dado pelo navegador:** pode variar entre versões. Os testes cobrem os fusos dos usuários; os outros nomes são aceitos como vierem.
- **Navegadores com proteção contra rastreamento** podem informar `UTC`. Vale o informado; no computador, só se a conta ainda não tem fuso.

## 10. Fora do Escopo Técnico

- O que está no FRD §8: escolha manual, outra hora de virada, fuso por idioma, proteção da ofensiva em viagem, recálculo do passado e aviso de troca.
- Política de privacidade: a F-22 cita o fuso entre os dados guardados.
- Datas de registros formatadas pelo navegador (D11).
