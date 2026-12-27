# Blueprint Técnico — Lembretes por notificação

> Implementa o [FRD](frd-reminders.md) (F-25, item 5 do Ciclo 1). Decisão de arquitetura: [ADR 0021](../adr/0021-scheduled-reminders-web-push.md). Ambiguidades do FRD resolvidas com o usuário em 2026-12-26. Branch `feat/F-25-reminders`, PR único.

## 1. Contexto

### 1.1 Resumo

O app passa a mandar notificações ao celular em quatro situações: primeira palavra, lembrete diário, ofensiva em perigo e volta após ausência. No máximo duas por dia por conta, nunca para quem já estudou no dia. O próprio app oferece os lembretes, no início sem termos e no fim de uma sessão de revisão; as configurações mudam o horário ou desligam.

O envio usa Web Push. O processo `worker` decide e envia; a API guarda preferências, ofertas e aparelhos; o service worker mostra a notificação e trata o toque.

### 1.2 Arquitetura relevante

- **Backend** (`backend/app/`): `domain/` (regras puras), `application/` (casos de uso, `AsyncSession` direto), `ports/`, `adapters/`, `api/v1/`, `workers/`. Python 3.14, SQLAlchemy 2.0 async, Pydantic v2, mypy strict, Ruff.
- **Worker** (`workers/loop.py`, `workers/__main__.py`): laço sequencial das filas de IA; o heartbeat já é uma tarefa paralela. `SessionFactory` abre sessões; nos testes, `single_session_factory(db)`.
- **Dia e ofensiva:** `domain/review.business_date(now)` (Brasília, `BUSINESS_TZ` em `domain/enrichment.py`); tabela `study_days`; `domain/progress.summarize_streak(days, today)`, que devolve `current` e `situation`.
- **Quantidade de cartões:** o Início mostra `summary.goal.remaining`. `application/languages/overview._due_count` já calcula o mesmo número por idioma, com `get_review_settings`, `review_candidates`, `day_counters` e `plan_session`.
- **Termos para praticar:** `application/practice/draw.eligible_candidates(db, user_id, language)` não vazio.
- **Sessão de login:** tabela `sessions` (`UserSession`); sair apaga a linha; sessão expirada é apagada no uso seguinte.
- **Configurações:** `GET`/`PUT /settings`; campos novos do `PUT` são opcionais e `None` mantém o valor (padrão de `sound_effects`).
- **Frontend:** React + TanStack Router/Query; `PwaUpdatePrompt` usa `useRegisterSW` com `registerType: "prompt"`; `SessionSummary.tsx` é o fim da sessão, com `animateSessionEnd` (confete até cerca de 3 s); `SettingsForm.tsx` tem a barra "Alterações não salvas" e `useBlocker`.
- **Segredos:** em produção, `/run/secrets/<nome do campo>`; em desenvolvimento, `.env`.

### 1.3 Decisões técnicas

| # | Decisão | Motivo |
|---|---|---|
| D1 | Envio numa tarefa assíncrona do processo `worker`, a cada 30 s, fora do laço das filas | RN-016; comparação das alternativas no ADR 0021 |
| D2 | Uma linha por conta, dia e horário, confirmada antes do envio, inclusive quando a decisão é não avisar | RN-015. Uma decisão por horário: desfazer uma nota às 19h20 não faz sair um aviso atrasado |
| D3 | Nova tentativa em memória, por aparelho, só após recusa certa | RN-014 e RN-015: reiniciar o worker perde a tentativa, não duplica |
| D4 | `pywebpush` cifra, `py-vapid` assina, `httpx` envia; o port devolve um resultado, sem exceções | Testado em Python 3.14: cifra, assina com `sub` em URL e decifra de volta. Sem exceção, o endereço do aparelho não vaza no log |
| D5 | `push_devices` com `session_id` como chave primária | Um login corresponde a um navegador, que tem um só registro. Sair da conta apaga em cascata (RN-013) |
| D6 | Chave privada só no `worker`; pública em variável de ambiente, entregue pela API | A API não envia nada |
| D7 | Sem chave pública, a API devolve `vapid_public_key: null` e o app esconde ofertas e o bloco das configurações | Desenvolvimento e testes seguem sem configuração |
| D8 | Service worker próprio com `injectManifest`, em `src/sw/` | Push e clique tipados e testáveis. Build conferido: mesma lista de precache do `generateSW` |
| D9 | O toque no aviso manda uma mensagem à janela aberta, que navega pelo router | Mantém a proteção de alterações não salvas (edge case do FRD) |
| D10 | Marcador do aceite no `localStorage`, com o id do usuário | Distingue "mesma conta voltou" (registra sozinho) de "outra conta entrou" (precisa aceitar). Não é credencial |
| D11 | A oferta conta no servidor quando o painel aparece | Sair sem escolher equivale a "Agora não" (RN-011) |
| D12 | Horário validado pelo padrão do schema (422 comum), sem código de erro do domínio | O campo é um seletor com valores fixos |
| D13 | `Urgency: high` | Validade curta; com `normal`, o Android pode segurar a entrega na economia de bateria |

## 2. Modelos de Dados

Migração `0014_reminders.py` (revises `0013`): só cria as três tabelas abaixo, então a imagem anterior roda no schema novo. O `downgrade` as apaga. Modelos em `adapters/db/models/reminder.py`, exportados em `models/__init__.py`.

### 2.1 `reminder_preferences` (`ReminderPreferences`)

| Coluna | Tipo | Nulo | Padrão | Origem |
|---|---|---|---|---|
| `user_id` | uuid, PK, FK `users.id` CASCADE | não | | |
| `enabled` | boolean | não | `false` | Lembretes ligados |
| `reminder_time` | `time` | não | `19:00` | RN-003 |
| `activated_at` | `timestamptz` | sim | | Data da ativação; gravada a cada passagem de desligado para ligado |
| `schedule_updated_at` | `timestamptz` | sim | | Última ativação ou mudança de horário |
| `offers_count` | `SmallInteger` | não | `0` | Ofertas feitas |
| `last_offer_at` | `timestamptz` | sim | | |
| `updated_at` | `timestamptz` | não | `now()` | |

Checks: `reminder_time` entre `06:00` e `21:00`, com minuto 0 ou 30 e segundo 0; `offers_count` de 0 a 2; `NOT enabled OR (activated_at IS NOT NULL AND schedule_updated_at IS NOT NULL)`. Conta sem linha equivale aos padrões (nunca ativado).

Situação derivada: `on` se `enabled`; `off` se desligado com `activated_at`; `never` nos outros casos.

### 2.2 `push_devices` (`PushDevice`)

| Coluna | Tipo | Nulo | Origem |
|---|---|---|---|
| `session_id` | uuid, PK, FK `sessions.id` CASCADE | não | RN-013 |
| `endpoint` | `String(2048)`, único | não | Dados de entrega |
| `p256dh` | `String(128)` | não | |
| `auth` | `String(64)` | não | |
| `created_at`, `updated_at` | `timestamptz` | não | |

A conta vem de `sessions.user_id`. Excluir a conta apaga as sessões e, com elas, os aparelhos. Nenhuma coluna desta tabela aparece em log, resposta da API ou mensagem de exceção.

### 2.3 `reminder_slots` (`ReminderSlot`)

| Coluna | Tipo | Nulo | Origem |
|---|---|---|---|
| `id` | uuid, PK | não | |
| `user_id` | uuid, FK `users.id` CASCADE | não | |
| `day` | `date` (Brasília) | não | Avisos enviados |
| `slot` | `String(16)`: `reminder`, `streak` | não | |
| `kind` | `String(16)`: `first_word`, `daily`, `streak`, `comeback` | sim | Nulo: decidido não avisar |
| `text_key` | `String(24)` (§6.2) | sim | Rodízio |
| `variant` | `SmallInteger` | sim | Rodízio |
| `created_at` | `timestamptz` | não | |

Únicos: (`user_id`, `day`, `slot`) e (`user_id`, `day`, `kind`); nulos não conflitam no segundo. Check: `kind`, `text_key` e `variant` todos nulos ou todos preenchidos; `slot` e `kind` só com os valores acima (migração `0015`, criada na revisão). Sem limpeza: no máximo duas linhas por conta e dia, e o rodízio e a RN-004 usam o histórico.

## 3. Componentes e Módulos

| Arquivo | Mudança | Requisitos |
|---|---|---|
| `domain/reminders.py` (novo) | Horários, decisão, ofertas, próximo lembrete | RN-001 a RN-008, RN-014, RF-003 |
| `domain/reminder_texts.py` (novo) | Todos os textos, plural, idioma e rodízio | RN-009 |
| `domain/push.py` (novo) | Validação do registro e lista de domínios | §5 do FRD |
| `adapters/db/models/reminder.py`, migração `0014` (novos) | §2 | §5 do FRD |
| `ports/push.py`, `adapters/push/web_push.py`, `tests/fakes/push.py` (novos) | Envio | RN-014, RN-015 |
| `application/reminders/state.py` (novo) | Monta o estado da conta para a decisão | RF-005 a RF-008 |
| `application/reminders/dispatch.py` (novo) | Reserva, envio e novas tentativas | RN-001, RN-002, RN-014, RN-015 |
| `application/reminders/preferences.py` (novo) | Leitura, ativação, ofertas, aparelho | RF-001 a RF-004, RF-010 |
| `application/review/session.py`, `application/languages/overview.py` | `_due_count` vira `goal_remaining`, pública, em `review/session.py` | RN-005 |
| `workers/reminders.py` (novo), `workers/__main__.py` | Tarefa de 30 s e montagem | RN-016 |
| `core/config.py`, `core/container.py`, `cli/__main__.py` | Chaves VAPID, provider, `generate-vapid-keys` | ADR 0021 |
| `api/v1/reminders.py`, `schemas/reminders.py` (novos); `settings.py`, `enrichment/settings_view.py`; `api/deps.py` | Contrato (§4) | RF-001 a RF-004, RF-010 |
| `deploy/compose.prod.yaml`, `.env.example` | Secret no `worker` e variáveis | ADR 0021 |
| `frontend/vite.config.ts`, `tsconfig.sw.json` (novo), `src/sw/` (novo) | Service worker | RF-009, RN-019 |
| `frontend/icons/badge.svg`, `public/notification-badge-96x96.png` (novos) | Ícone pequeno | RN-018 |
| `frontend/src/features/reminders/` (novo) | Permissão, registro, sincronização, painel, bloco das configurações | RF-001 a RF-004, RF-010, RN-010 a RN-013, RN-017 |
| `FirstSteps.tsx`, `SessionSummary.tsx`, `ContinueButton.tsx`, `SettingsForm.tsx`, `form-values.ts`, `useLogout.ts`, `main.tsx`, `routes/_authenticated.tsx` | Pontos de encaixe | idem |

## 4. Interfaces

### 4.1 API

Todas exigem sessão; as que alteram estado passam por `verify_origin`. Tag `reminders`.

**`GET /api/v1/reminders`** e resposta das outras duas rotas:

```json
{
  "status": "never | on | off",
  "reminder_time": "19:00",
  "offer": "first | second | null",
  "first_word_available": true,
  "next_reminder": "today | tomorrow",
  "vapid_public_key": "B... | null"
}
```

- `offer`: §6.4. `first_word_available`: conta sem termos em nenhum idioma e que nunca estudou (RN-004). `next_reminder`: `today` se agora é antes do horário de hoje.

**`POST /api/v1/reminders/offers`**, corpo `{"offer": "first" | "second"}`: registra a oferta mostrada. Só soma se for a próxima (`first` com 0 feitas, `second` com 1), num `UPDATE` condicional; repetida ou fora de ordem, devolve o estado sem mudar nada.

**`PUT /api/v1/reminders/device`**, corpo `{"endpoint", "p256dh", "auth", "activate": bool}`: registra o aparelho da sessão atual (§6.6). `activate: true` também liga os lembretes. Registro inválido ou de domínio desconhecido: 422 (`invalid_push_subscription`, novo em `ErrorCode`), com log só do domínio.

**`GET`/`PUT /api/v1/settings`**: a resposta ganha `reminders_enabled` e `reminder_time`; o pedido ganha os dois, opcionais (`None` mantém). `reminder_time` segue `^((0[6-9]|1[0-9]|20):(00|30)|21:00)$`. Gravados na mesma transação do resto.

Não há rota para retirar o aparelho: sair da conta já o apaga (D5).

### 4.2 Mensagem do push

JSON cifrado: `{"title": str, "body": str, "url": "/capture" | "/review" | "/practice" | "/"}`. Cabeçalhos: `TTL`, `Urgency: high`, `Topic: reminder`, `Content-Encoding: aes128gcm`, `Content-Type: application/octet-stream`, `Authorization: vapid ...` (`sub` = `https://{APP_DOMAIN}`, `aud` = origem do endpoint, `exp` = 12 h).

### 4.3 Configuração

| Variável | Onde | Padrão |
|---|---|---|
| `VAPID_PRIVATE_KEY` | dev: `.env`; produção: `/run/secrets/vapid_private_key`, só no `worker` | vazio = nada é enviado |
| `VAPID_PUBLIC_KEY` | `.env`, lida pela `api` e pelo `worker` | vazio = recurso escondido |
| `PUSH_TIMEOUT_SECONDS` | `.env` | `10` |

As duas chaves são base64url sem `=`: a privada com os 32 bytes crus (43 caracteres) e a pública com o ponto não comprimido (87 caracteres).

`python -m app.cli generate-vapid-keys --out <arquivo>`: grava a privada com modo `600`, recusa arquivo existente e imprime **só a pública**.

### 4.4 Telas

Textos e medidas dos mockups aprovados (canvas "Mockups do Nexo", linha F-25). Usar os tokens do projeto, não os hexadecimais.

**Início (`FirstSteps`)** — quadros `LembretesInicio` e `LembretesInicioAtivado`
- Botão de texto "Me lembre mais tarde", violeta, sem fundo, 44 px de altura, 15 px, com ícone de sino, abaixo dos dois botões. Aparece se `first_word_available`, `status` diferente de `off`, o aparelho pode ser ativado e ainda não recebe.
- Depois de ativar, no lugar dele, o aviso verde (`success-soft`/`success-text`, raio 14, ícone de check): "**Combinado!** Hoje às 19h a gente te lembra." ou "Amanhã às…", conforme `next_reminder`. Dura até sair da tela; ao voltar, nem botão nem aviso.
- Falha: `toast.error("Não foi possível ativar os lembretes. Tente novamente.")`.

**Painel do fim da sessão (`ReminderOfferPanel`)** — quadros `LembretesFimB`, `LembretesFimSegunda`, `LembretesFimOutroCelular`, `LembretesFimEsperando`, `LembretesFimFalha`
- `Dialog` do base-ui preso à parte de baixo: raio 24 em cima, sobreposição `rgba(34,24,79,.5)`, padding 22/20/18 mais a área segura, conteúdo centralizado, ilustração de 92 px, título de 24 px, corpo de 16 px. Sobe com animação curta; sem animação com "reduzir movimento".

| Oferta | Título | Corpo |
|---|---|---|
| `first` | Quer um lembrete amanhã? | Às 19h, só se você ainda não tiver estudado. Se a ofensiva estiver em risco, mais um aviso às 21h30. |
| `second` | 3 dias seguidos! Quer ajuda para manter? (com o número real da ofensiva) | A gente avisa às 19h se você ainda não tiver estudado, e às 21h30 se a ofensiva estiver em risco. |
| `other_device` | Quer os lembretes neste celular também? | O de `first` |

- "19h" é sempre o `reminder_time` da conta, escrito como `19h` ou `19h30`. Com horário de 20h ou mais, a parte das 21h30 sai do texto, porque os dois avisos viram um (RN-006).
- Botões "Quero o lembrete" (52 px) e "Agora não" (texto, 48 px). Rodapé: "Dá para mudar o horário ou desligar nas configurações."
- Esperando o Android: o primeiro botão fica desabilitado com "Aguardando permissão…". Falha: "Não foi possível ativar os lembretes. Tente novamente." em `danger-text`, `role="alert"`, acima dos botões, e a oferta continua aberta. Negada ou expirada: fecha sem mensagem.
- Tocar fora, Esc e o voltar do Android equivalem a "Agora não".
- Depois de ativar (quadro `LembretesFimAtivado`): o painel fecha e o aviso verde aparece abaixo do cartão da meta: "**Combinado!** Amanhã às 19h, se você ainda não tiver estudado."

**Configurações (`RemindersSection`)** — quadros `LembretesConfiguracoes` e `DesktopLembretes`
- Bloco "Lembretes" depois do Áudio no celular; no desktop, no topo da coluna direita, antes de "Uso de IA". Como a ordem muda entre os dois, posicionar com `useIsDesktop`, sem renderizar o bloco duas vezes.
- Interruptor "Lembrar de estudar" / "Só nos dias em que você ainda não estudou."
- Com o interruptor ligado: "Horário" / "Com a ofensiva em risco, mais um aviso às 21h30." (linha de ajuda escondida com 20h ou mais), seletor de 06:00 a 21:00.
- Situação do aparelho, só com o interruptor ligado **e salvo**:

| Situação | Texto | Cor |
|---|---|---|
| Recebendo | **Este celular recebe os avisos** | verde |
| Não ativado | **Este celular ainda não recebe** Falta permitir as notificações. + botão "Ativar neste celular" | neutra |
| Bloqueado | **Notificações bloqueadas** Para liberar: Configurações do Android › Apps › Nexo › Notificações. | âmbar |
| Sem suporte | **Este navegador não recebe avisos** Abra o Nexo pelo app instalado no celular. | neutra |
| Computador | **Os avisos chegam só no celular** Entre no Nexo pelo celular para ativar. | neutra |

### 4.5 Service worker (`src/sw/sw.ts`)

- `message` com `type: "SKIP_WAITING"` → `skipWaiting()` (é o que o `useRegisterSW` envia ao tocar em "Atualizar").
- `precacheAndRoute(self.__WB_MANIFEST)`, `cleanupOutdatedCaches()` e `NavigationRoute` para `index.html` com `denylist: [/^\/api\//]`. Nenhuma outra rota: `/api` continua sem cache.
- `push` → `showReminder`; `notificationclick` → `openReminder` (§6.7).
- Sem `skipWaiting()` nem `clientsClaim()` automáticos.

## 5. Gestão de Estado

**Conta.** As transições são as do §6 do FRD. Quem muda o estado:

| Transição | Ação | Efeito |
|---|---|---|
| nunca/desligado → ligado | `PUT /reminders/device` com `activate`, ou `PUT /settings` | `activated_at` e `schedule_updated_at` = agora; reinicia a RN-004 e a RN-007 |
| ligado → desligado | `PUT /settings` | `enabled = false`; o resto fica |
| ligado → ligado | `activate` repetido | nada muda |
| mudança de horário | `PUT /settings` | `schedule_updated_at` = agora |

**Horário do dia.** Sem linha → linha gravada (avisar ou não). É definitivo: não há volta nem segunda decisão. Dois processos ao mesmo tempo: o `INSERT ... ON CONFLICT DO NOTHING RETURNING` só devolve a linha a um deles, e só ele envia.

**Envio, em memória.** Reservado → enviando → aceito, descartado, removido (404/410) ou nova tentativa. Um reinício encerra tudo que estava em memória.

**Aparelho, no `localStorage`:**

| Chave | Valor | Uso |
|---|---|---|
| `reminders:accepted` | `{userId, state: "pending" \| "active"}` | `pending`: aceitou e o sistema ainda não concedeu. `active`: registrado |
| `reminders:offered` | lista de ids de usuário | A oferta de outro celular já apareceu aqui para essa conta (RF-004) |

`localStorage` indisponível ou com valor inválido equivale a vazio.

## 6. Lógica de Negócio

### 6.1 `domain/reminders.py`: horários

```python
STREAK_TIME = time(21, 30)
MERGE_FROM = time(20, 0)
TOLERANCE = timedelta(hours=1)

def due_slots(prefs, now) -> list[SlotWindow]:
    # em ordem: REMINDER antes de STREAK
    today = business_date(now)
    reminder_at = at(today, prefs.reminder_time)        # em BUSINESS_TZ
    streak_at = at(today, STREAK_TIME)
    due = []
    if prefs.schedule_updated_at <= reminder_at <= now < min(reminder_at + TOLERANCE, streak_at):
        due.append(REMINDER)
    if prefs.activated_at <= streak_at <= now < streak_at + TOLERANCE:
        due.append(STREAK)
    return due

def validity(slot, kind, today) -> datetime:
    return end_of_day(today) if kind is STREAK else at(today, STREAK_TIME)

def retry_deadline(slot_at, valid_until) -> datetime:
    return min(slot_at + TOLERANCE, valid_until)
```

`schedule_updated_at <= reminder_at` resolve "ativa às 20h com horário em 19h" e "muda o horário para um que já passou". Com horário de 20h ou mais e o worker parado até depois das 21h30, o horário da ofensiva assume.

### 6.2 Decisão (`decide`)

```python
@dataclass(frozen=True)
class AccountState:
    today: date
    studied_today: bool
    streak: int                     # ofensiva viva, contando até ontem
    last_study_day: date | None
    first_term_day: date | None     # termo mais antigo existente; None = sem termos
    activated_day: date
    first_word_day: date | None     # 1º aviso "primeira palavra" desde a ativação
    kinds_today: frozenset[NoticeKind]
    cards: int                      # goal.remaining do idioma ativo
    can_practice: bool
    language: Language

def decide(slot, reminder_time, s) -> Notice | None:      # Notice(kind, text_key, target)
    if s.studied_today: return None                       # RN-001
    in_danger = s.streak >= 2
    if slot is STREAK or (in_danger and reminder_time >= MERGE_FROM):      # RN-006
        if not in_danger or STREAK in s.kinds_today: return None
        return streak_notice(s)
    if s.first_term_day is None:                          # RN-004
        if s.last_study_day is not None: return None
        if s.first_word_day is None or (s.today - s.first_word_day).days in (2, 6):
            return Notice(FIRST_WORD, "first_word", "/capture")
        return None
    reference = max(s.last_study_day or s.first_term_day, s.activated_day)  # RN-007
    n = (s.today - reference).days
    if n <= 2: return daily_notice(s)
    if n in (3, 7): return Notice(COMEBACK, "comeback", "/")
    return None

def daily_notice(s):                                      # RN-005
    if s.cards > 0:     return Notice(DAILY, "daily_cards", "/review")
    if s.can_practice:  return Notice(DAILY, "daily_practice", "/practice")
    return Notice(DAILY, "daily_generic", "/")

def streak_notice(s):
    target = "/review" if s.cards > 0 else "/practice" if s.can_practice else "/"
    return Notice(STREAK, "streak", target)
```

`first_word_day` só considera linhas com `created_at >= activated_at`. O 3º e o 7º dia contam a partir do primeiro aviso que saiu de fato.

### 6.3 Textos (`domain/reminder_texts.py`)

- `TEXTS: dict[text_key, tuple[Text, ...]]` com os textos do FRD §4 e marcadores `{language}`, `{cards}`, `{streak}`, `{next}`. O nome do idioma é `LANGUAGES[lang].name_pt.lower()`.
- Singular quando `cards == 1`: "1 cartão esperando por você", "Seu cartão está pronto.", "1 cartão para hoje."
- Ofensiva: com cartões, os corpos do FRD; sem cartões e com prática, os corpos trocados de (a) e (c); sem os dois, sempre (b).
- `pick_variant(count, last_used: Mapping[int, date]) -> int`: a menos recente, e as nunca usadas primeiro (`min` por `(last_used.get(i, date.min), i)`). `last_used` é por `text_key` e conta.
- `render(notice, state, variant) -> PushMessage(title, body, url)`. Nenhum termo ou frase do usuário entra aqui (RN-009).

### 6.4 Ofertas (`offer_for`)

```python
def offer_for(status, offers_count, last_offer_at, streak, now):
    if status != "never": return None                     # ligado ou desligado pelo usuário
    if offers_count == 0: return "first"
    if offers_count == 1 and streak >= 3 and \
       (business_date(now) - business_date(last_offer_at)).days >= 3: return "second"
    return None
```

A oferta em outro celular é decidida no app, porque depende do aparelho: `status == "on"`, o aparelho pode ser ativado, não recebe e o usuário não está em `reminders:offered`. "Me lembre mais tarde" não registra oferta (RN-011).

### 6.5 Envio (`application/reminders/dispatch.py`)

```python
class ReminderDispatcher:                    # guarda as novas tentativas em memória
    async def tick(self):
        now = clock.now()
        await self._retry_due(now)
        for user_id, prefs in await enabled_preferences():
            for slot in due_slots(prefs, now):
                try: await self._process(user_id, prefs, slot)
                except Exception: logger.exception("reminder_failed", user_id=..., slot=...)

    async def _process(self, user_id, prefs, slot):
        async with session_factory() as db:
            if await slot_exists(db, user_id, today, slot): return
            state = await load_account_state(db, user_id, prefs, now)
            devices = await load_devices(db, user_id)
            notice = decide(slot, prefs.reminder_time, state) if devices else None
            claimed = await claim_slot(db, user_id, today, slot, notice, variant)  # ON CONFLICT DO NOTHING
            await db.commit()                 # antes de qualquer envio (RN-015)
        if claimed and notice:
            for device in devices: await self._send(device, message, ...)
```

- Conta sem aparelho também grava a linha, com `kind` nulo: ativar o celular às 19h20 não dispara o aviso das 19h.
- `_send` calcula o TTL na hora (`valid_until - agora`, em segundos; se for zero ou menos, descarta) e trata o resultado:

| Resultado do port | Quando | Ação |
|---|---|---|
| `ACCEPTED` | 2xx | log `reminder_sent` |
| `GONE` | 404, 410 ou chave do aparelho que não cifra | apaga o aparelho, se o endpoint ainda for o mesmo |
| `RETRY` | 429, 503, falha ao conectar | tenta de novo após `Retry-After` (segundos ou data; padrão 60 s, mínimo 30 s), se couber em `retry_deadline`; senão, descarta com log |
| `UNCERTAIN` | tempo esgotado depois de conectar, conexão perdida, outros 5xx | não repete; log |
| `REJECTED` | outros 4xx (ex.: 403 da chave VAPID) | não repete nem apaga; log de erro |

- Antes de cada nova tentativa, reler do banco: lembretes ligados, dia ainda não estudado, aparelho ainda registrado com o mesmo endpoint **e a mesma conta**.
- O envio é um aparelho por vez, com tempo limite de 10 s no total. Conectar tem metade desse prazo, para a falha ao conectar continuar sendo `RETRY`; estourar o total é `UNCERTAIN`. Nenhuma transação fica aberta durante o envio.
- Log: `user_id`, `slot`, `kind`, domínio do serviço, código HTTP, latência. Nunca endpoint, chaves nem texto.

`load_account_state` usa `study_days` (com `summarize_streak`), `min(terms.created_at)` no dia de Brasília, `reminder_slots`, o idioma ativo, `goal_remaining` e `eligible_candidates`.

`workers/reminders.py: run_reminders(dispatcher, *, stop, tick_seconds=30)`: laço com `try/except` por volta e espera por `stop`. Em `__main__.py`, a tarefa começa antes de `run_worker` e, no `finally`, `stop.set()` e `await` dela: o envio em curso termina. Chave privada ou pública ausente: aviso `vapid_keys_missing` e a tarefa não começa. Par que não combina: erro `vapid_keys_mismatch` e a tarefa não começa; as filas seguem.

### 6.6 Registro do aparelho (`register_device`)

1. Validar (`domain/push.py`): `https`, sem usuário nem porta diferente de 443, domínio `fcm.googleapis.com` ou terminado em `.push.services.mozilla.com`, `.push.apple.com` ou `.notify.windows.com`; `p256dh` com 65 bytes começando em `0x04`; `auth` com 16 bytes. O servidor faz requisições a esse endereço, daí a lista.
2. Apagar o registro com o mesmo endpoint em **outra** sessão: o aparelho passa a ser só da conta atual (RN-013).
3. `INSERT ... ON CONFLICT (session_id) DO UPDATE`: o registro renovado substitui o antigo.
4. Com `activate`, ligar, se ainda não estiver ligado.

O id da sessão vem de uma dependência nova, `CurrentSessionId`, que busca `sessions.id` pelo hash do cookie. `AuthenticatedUser` não muda.

### 6.7 Service worker

```ts
async function showReminder(sw, data) {
  const windows = await sw.clients.matchAll({ type: "window", includeUncontrolled: true });
  if (windows.some((w) => w.focused)) return;                       // RN-019
  const { title, body, url } = parseReminder(data);                 // inválido: "Nexo" / "Veja por onde continuar." / "/"
  await sw.registration.showNotification(title, {
    body, lang: "pt-BR", icon: "/pwa-192x192.png", badge: "/notification-badge-96x96.png",
    tag: "reminder", renotify: true, data: { url },
  });
}

async function openReminder(sw, notification) {
  notification.close();
  const url = safeUrl(notification.data);                           // só os quatro destinos
  const [open] = await sw.clients.matchAll({ type: "window", includeUncontrolled: true });
  if (open) {
    try { await open.focus(); open.postMessage({ type: "OPEN_REMINDER", url }); return; }
    catch { /* sem permissão para focar: abre outra janela */ }
  }
  await sw.clients.openWindow(url);
}
```

Só esconder com o app em foco é permitido: o navegador exige notificação visível nos outros casos.

O app escuta `OPEN_REMINDER` em `main.tsx`, no módulo e não num efeito, para não perder a mensagem enquanto carrega, e chama `router.navigate({ to: url })`. O `useBlocker` das configurações continua valendo. Sem sessão, a rota protegida leva ao login com `redirect` para o destino (RF-009).

### 6.8 Permissão e registro no app (`features/reminders/device.ts`)

```ts
async function activateDevice(userId, publicKey): Promise<"active" | "denied" | "dismissed" | "failed">
  setMarker({ userId, state: "pending" })
  const permission = await Notification.requestPermission()   // no toque, sem await antes
  if (cancelado) return "dismissed"                           // "Agora não" enquanto esperava
  if (permission === "denied") { clearMarker(); return "denied" }
  if (permission === "default") return "dismissed"            // Chrome 155+: pode expirar; o marcador fica
  try { await registerDevice({ activate: true }); setMarker(active); return "active" }
  catch { return "failed" }
```

- `registerDevice`: `serviceWorker.ready` (limite de 10 s) → `getSubscription()`; se a `applicationServerKey` dela for diferente da atual, `unsubscribe()`; → `subscribe({ userVisibleOnly: true, applicationServerKey })` → `PUT /reminders/device`.
- "Agora não" apaga um marcador `pending`: permissão concedida depois disso não registra nada.
- `ReminderSync`, montado em `_authenticated.tsx`, age ao abrir o app e quando a permissão muda (`navigator.permissions.query({ name: "notifications" })`, evento `change`):

| Permissão | Marcador | Ação |
|---|---|---|
| concedida | `pending`, mesmo usuário | registrar com `activate: true` (RN-012) |
| concedida | `active`, mesmo usuário | registrar com `activate: false`: renova o registro e cobre sair e voltar à mesma conta |
| concedida | de outro usuário | `unsubscribe()` local, marcador mantido: a conta nova precisa aceitar |
| qualquer outra | qualquer | nada |

- `ReminderSync` também fecha as notificações com `tag: "reminder"` ao abrir e a cada volta ao primeiro plano (`visibilitychange`). Falha na sincronização é silenciosa; repete na próxima abertura.
- `useLogout`: antes de limpar o estado, `unsubscribe()` local, com limite de 2 s e sem impedir a saída. O marcador fica. O servidor já apagou o aparelho com a sessão.
- `deviceStatus`: `computer` (sem Android, iPhone ou iPad no agente do usuário; iPad moderno = "Macintosh" com toque), `unsupported` (falta `serviceWorker`, `PushManager` ou `Notification`), `blocked` (`denied`), `active` (concedida, com assinatura e marcador `active` do usuário) ou `inactive`.

### 6.9 Momento do painel (`useReminderOffer`)

- Busca `GET /reminders` ao montar o fim da sessão, com `refetchOnMount: "always"`: a ofensiva acabou de mudar.
- Espera a partir da montagem: 3.000 ms com comemoração e movimento; 1.500 ms sem comemoração ou com "reduzir movimento". Se a resposta chegar depois, o painel abre ao chegar.
- Toque em "Voltar ao início", "Praticar frases" ou "Continuar revisando" antes disso, com oferta disponível: `preventDefault`, o painel abre na hora e, depois da resposta, o app segue para o destino. Sem oferta, ou com a resposta ainda pendente, o link funciona normalmente.
- "Desfazer" não abre o painel: volta à revisão e cancela a espera.
- Ao abrir: `POST /reminders/offers` (`first`/`second`) ou anotar em `reminders:offered` (`other_device`). Uma vez por montagem da tela.

### 6.10 Salvar nas configurações

No envio do formulário, já validado: se o interruptor passou de desligado a ligado e `deviceStatus` é `inactive`, chamar `activateDevice` **antes de qualquer `await`** (o pedido precisa do toque) e seguir com o `PUT /settings` sem esperar a resposta do sistema. Os dois são independentes: negar a permissão não desfaz o salvamento. Falha no registro: toast de erro da §4.4. "Ativar neste celular" chama `activateDevice` direto.

## 7. Tarefas de Implementação

### 7.1 Sessões de desenvolvimento

| Sessão | Tarefas | Entrega | Leitura inicial | Modo |
|---|---|---|---|---|
| 1 | T-001, T-002 | Tabelas, decisão e textos | §1.2, §1.3, §2, §6.1 a §6.4; FRD §4; `domain/progress.py`, `models/study_day.py`, migração `0013` | autônoma |
| 2 | T-003, T-004 | Aviso decidido, reservado e enviado, com fakes | §4.2, §4.3, §5, §6.5, §6.6 (validação); `adapters/tts/google_cloud.py`, `core/{config,container}.py`, `languages/overview.py`, `practice/draw.py` | autônoma |
| 3 | T-005, T-006 | Worker enviando no horário; contrato da API e client | §4.1, §5, §6.4 a §6.6; `workers/{loop,__main__}.py`, `api/deps.py`, `api/v1/settings.py`, `enrichment/settings_view.py`, `test_isolation.py` | autônoma |
| 4 | T-007, T-008 | Service worker próprio; permissão, registro e toque no aviso | §4.5, §5 (aparelho), §6.7, §6.8; `vite.config.ts`, `PwaUpdatePrompt.tsx`, `main.tsx`, `_authenticated.tsx`, `useLogout.ts` | autônoma |
| 5 | T-009, T-010 | Bloco nas configurações e "Me lembre mais tarde" | §4.4, §6.8, §6.10; `SettingsForm.tsx`, `form-values.ts`, `FirstSteps.tsx` | autônoma |
| 6 | T-011, T-012 | Painel do fim da sessão e documentação | §4.4, §6.4, §6.9; `SessionSummary.tsx`, `session-end-animation.ts`, `ReviewSession.tsx`, `SessionEnd.test.tsx`; `deploy/README.md` §7 e §9 | autônoma |
| — | T-013 | Chaves na VPS, PR, deploy e validação | T-013 | operacional |

**Execução autônoma** (blueprint commitado, branch `feat/F-25-reminders` criada, árvore limpa), em dois lotes, backend e frontend:

```
/blueprint-sessions docs/reminders/blueprint-reminders.md 1 2 3 --fix-medium
/blueprint-sessions docs/reminders/blueprint-reminders.md 4 5 6 --fix-medium
```

O `--fix-medium` se justifica pelo risco de aviso duplicado e de aviso para a conta errada.

**Abertura manual:**
> Implemente a sessão *N* do blueprint `docs/reminders/blueprint-reminders.md` (T-xxx) com a skill feature-development.

**Encerramento de toda sessão:** `just lint`, `just typecheck` e `just test` verdes; a partir da sessão 4, também `just build-frontend`; commit (no workflow, pelo agente; na manual, só depois da aprovação); desvios no corpo do commit e numa nota "Ajuste na implementação" na tarefa.

**Checagens manuais no Android (do usuário; não impedem as sessões):**

| Depois da sessão | Conferir |
|---|---|
| 1 a 3 | Nada no celular |
| 4 | Aviso "Nova versão disponível" ainda atualiza o app |
| 5 | Pedido do sistema ao ativar e ao salvar; as situações do aparelho; bloquear e desbloquear |
| 6 | O painel após a comemoração; notificação recebida com o app fechado, em segundo plano, com a tela bloqueada e em foco; toque no aviso; logo e ícone pequeno |

Para testar no celular antes do deploy: chaves de desenvolvimento no `.env`; `just dev-backend`, `just dev-worker`; `just build-frontend` e `pnpm --dir frontend preview --port 5173` (o servidor de desenvolvimento não tem service worker); celular no cabo, com encaminhamento da porta 5173 em `chrome://inspect`. Em `localhost` o push funciona sem HTTPS. Para ver um aviso logo, escolher o próximo horário cheio ou meia hora.

### 7.2 Fase A — Base

#### T-001 — Migração e modelos
- **O que:** §2; `make_reminder_preferences`, `make_push_device` e `make_reminder_slot` em `tests/factories.py`.
- **Dependências:** nenhuma. **Complexidade:** Baixa.
- **Aceite:** upgrade e downgrade funcionam; modelo e migração sem diferença; §5 do FRD coberto.
- **Testes:** integração — checks de horário (05:30, 06:00, 19:15, 21:00, 21:30), de ofertas e de `enabled` sem ativação; as duas unicidades de `reminder_slots`, com `kind` nulo repetido aceito; apagar a sessão apaga o aparelho; apagar o usuário apaga tudo; `test_migrations.py` com ida e volta da `0014`.

#### T-002 — Domínio: decisão, horários, textos e ofertas
- **O que:** `domain/reminders.py` e `domain/reminder_texts.py` (§6.1 a §6.4).
- **Dependências:** nenhuma. **Complexidade:** Alta.
- **Aceite:** RN-001 a RN-009, RN-014 (validade), RF-003, RF-009 (destinos); critérios 4 e 5 do FRD.
- **Testes:** unit, com relógio fixo em Brasília:
  - RN-004: dias 1, 3 e 7 contados do primeiro aviso; ativar antes e depois do horário; termo adicionado no meio; já estudou e ficou sem termos;
  - RN-005: a ordem dos três conteúdos e os destinos;
  - RN-006: ofensiva de 1 e de 2 dias; horários 19:30, 20:00 e 21:00; não repetir às 21h30; sem cartões e sem prática;
  - RN-007: tabela inteira, dias 0 a 9, com referência no último estudo, no primeiro termo e na ativação;
  - janelas: um segundo antes, no horário, 59 min 59 s e 1 h depois; ativação e mudança de horário depois do horário; virada do dia em UTC;
  - textos: singular e plural, os dois idiomas, todas as variações antes de repetir, ofensiva sem cartões só com (b);
  - ofertas: cada linha de `offer_for`, com 2 e 3 dias de distância e ofensiva de 2 e 3.

> **Ajuste na implementação (sessão 1):** a ofensiva sem cartões nem termos para praticar usa o `text_key` próprio `streak_idle`, com o texto (b) apenas. Assim `pick_variant(len(TEXTS[text_key]), ...)` vale para todos os textos, e o rodízio de `streak` não é afetado. `PushMessage` fica em `domain/reminder_texts.py`; `due_slots` recebe `ReminderSchedule` (preferências de uma conta ligada).

### 7.3 Fase B — Envio

#### T-003 — Port, adapter Web Push, chaves e CLI
- **O que:** `ports/push.py` (`PushSender.send(target, message, ttl_seconds) -> PushResult`), `domain/push.py`, `adapters/push/web_push.py`, `tests/fakes/push.py`, configuração (§4.3), `get_push_sender`, conferência do par de chaves, `generate-vapid-keys`. Dependências: `pywebpush` e `py-vapid`, com `uv add`; as duas não têm tipos, então usar um override do mypy só para `pywebpush.*` e `py_vapid.*`. Não usar `webpush()` nem `WebPusher.send()`, só `encode()`; assinar com `Vapid02.from_string(...).sign(...)`.
- **Dependências:** nenhuma. **Complexidade:** Média.
- **Aceite:** RN-014 e RN-015 no nível do envio; §4.2; nenhum dado do aparelho em log.
- **Testes:** unit, com `httpx.MockTransport` e um par de chaves gerado no teste — cabeçalhos; o corpo decifrado é o JSON enviado; assinatura válida com `aud` e `sub`; cada linha da tabela de resultados; `Retry-After` em segundos, em data e inválido; redirecionamento não seguido; validação do registro (http, IP, porta, domínio parecido como `fcm.googleapis.com.evil.com`, chaves curtas); logs capturados sem endpoint; CLI recusa sobrescrever e não imprime a privada; configuração vazia vira `None`.

> **Ajuste na implementação (sessão 2):** `PushTarget`, `PushOutcome` e `PushResult` ficam em `domain/push.py`, com `repr` sem os dados do aparelho. O adapter baixa o logger do `httpx` para `WARNING`, porque em `INFO` ele registra a URL inteira (o endereço do aparelho). Se a assinatura VAPID falhar, o resultado é `REJECTED` (nada sai e o aparelho não é apagado).

#### T-004 — Estado da conta e envio
- **O que:** `application/reminders/{state,dispatch}.py` (§6.5); `goal_remaining` extraída.
- **Dependências:** T-001, T-002, T-003. **Complexidade:** Alta.
- **Aceite:** RF-005 a RF-008, RN-001, RN-002, RN-005, RN-008, RN-013 a RN-015; critérios 3, 4 e 7 do FRD.
- **Testes:** integração, com `FakeClock` e fake do push:
  - a quantidade no texto é igual à de `GET /review/session` para os mesmos dados, com limite diário e parte da meta feita;
  - nota desfeita antes do horário volta a valer; desfeita depois da decisão não gera aviso;
  - novo `ReminderDispatcher` no mesmo minuto não reenvia (reinício do worker); a linha já existe no banco quando o fake recebe o envio;
  - duas reservas concorrentes, uma só vence (sessões reais);
  - 429 e 503 repetem no prazo; estudar, desligar, sair ou trocar de conta entre as tentativas cancela; fim da tolerância descarta; `UNCERTAIN` não repete;
  - 410 apaga só aquele aparelho; dois aparelhos, um aceito e um recusado, repete só o segundo;
  - conta sem aparelho grava a linha e não envia; erro numa conta não impede as outras;
  - idioma ativo coreano sem termos, com inglês em uso: genérico, em coreano.

> **Ajuste na implementação (sessão 2):** falha ao enviar para um aparelho (ou numa nova tentativa) é registrada como `reminder_send_failed`, só com o tipo do erro, sem traceback (os parâmetros do SQL levariam o endereço ao log), e não impede os demais aparelhos. `reminder_failed`, com traceback, fica para a decisão e a reserva.

> **Ajuste depois da revisão:** as preferências da conta são relidas na sessão da reserva; desligar ou mudar o horário enquanto outras contas recebem já vale nessa volta.

#### T-005 — Tarefa do worker e produção
- **O que:** `workers/reminders.py`, montagem em `__main__.py`, secret `vapid_private_key` no serviço `worker` do `compose.prod.yaml`, `.env.example`.
- **Dependências:** T-004. **Complexidade:** Média.
- **Aceite:** RN-016, critério 7.
- **Testes:** integração — com um LLM falso preso num item, o aviso sai no horário; exceção numa volta não encerra a tarefa; `stop` espera o envio em curso; sem chaves ou com par errado, a tarefa não começa e o laço das filas segue. `docker compose config` do compose de produção válido.

> **Ajuste na implementação (sessão 3):** a conferência das chaves e a criação da tarefa ficam em `start_reminders`, em `workers/reminders.py`, para serem testáveis fora do `__main__.py`.

### 7.4 Fase C — Contrato

#### T-006 — API e client
- **O que:** §4.1, `application/reminders/preferences.py` (§6.4, §6.6), `CurrentSessionId`, `invalid_push_subscription` em `ErrorCode`, `just gen-client`, handlers padrão do MSW (`GET /reminders` com `vapid_public_key: null`; `defaultSettings` com os campos novos).
- **Dependências:** T-001, T-002, T-003 (validação). **Complexidade:** Média.
- **Aceite:** RF-003, RF-010, RN-011 a RN-013; critérios 6 e 8 do FRD.
- **Testes:** api — estado padrão sem linha; `activate` liga e é idempotente; religar atualiza a ativação; `PUT /settings` sem os campos mantém; horário fora do padrão dá 422; oferta repetida e fora de ordem não soma; duas ofertas simultâneas somam uma; o mesmo endpoint em outra conta muda de dono; registro renovado na mesma sessão substitui; sair apaga o aparelho; sem sessão, 401; sem `Origin`, 403; a resposta nunca traz o endpoint; `test_isolation.py` com lembretes, ofertas e aparelhos da outra conta intactos.

> **Ajuste na implementação (sessão 3):** `register_device` trava o endereço (`pg_advisory_xact_lock`) para dois registros simultâneos do mesmo aparelho não estourarem a unicidade, e troca o erro do banco por `DeviceRegistrationFailed`, porque a mensagem do SQLAlchemy levaria o endereço ao log. O horário fora do padrão em `PUT /settings` é recusado pelo schema (422 padrão do FastAPI, sem `ErrorCode` próprio).
>
> **Ajuste na revisão:** o 422 de corpo malformado, em toda a API, traz só `type`, `loc` e `msg`: o padrão do FastAPI devolvia o corpo enviado, com o endereço do aparelho.

### 7.5 Fase D — App

#### T-007 — Service worker e ícone
- **O que:** `strategies: "injectManifest"`, `srcDir: "src/sw"`, `filename: "sw.ts"`; `globPatterns` e `globIgnores` atuais passam para `injectManifest`; `workbox-precaching` e `workbox-routing` como dependências de desenvolvimento, na versão do `workbox-window`; `tsconfig.sw.json` (`lib: ["ES2023", "WebWorker"]`, `types: ["vitest/globals", "vite-plugin-pwa/client"]`), referenciado no `tsconfig.json`, e `src/sw` excluído do `tsconfig.app.json`; `sw.ts` fino e `reminder.ts` com as funções da §6.7; `icons/badge.svg` e o PNG de 96 px.
- **Ícone:** balão do `favicon.svg` em branco, fundo transparente e "n" recortado com `<mask>`; PNG gerado com o `sharp` que o `assets-generator` já traz. O Android usa só a transparência.
- **Dependências:** nenhuma. **Complexidade:** Média.
- **Aceite:** RF-009, RN-018, RN-019; atualização pelo aviso e `/api` fora do service worker, como hoje.
- **Testes:** unit de `reminder.ts`, com `sw` falso — janela em foco não mostra; em segundo plano e sem janela mostra; corpo inválido usa o texto padrão; destino desconhecido vira `/`; clique com janela aberta, sem janela e com `focus()` recusado. Build: `dist/sw.js` existe, contém a exclusão de `/api/` e `SKIP_WAITING`, e a lista de precache só ganha o ícone novo.

> **Ajuste na implementação (sessão 4):** o que o service worker e o app compartilham (os quatro destinos, a mensagem `OPEN_REMINDER` e a `tag`) fica em `src/lib/reminder.ts`, porque o app não pode importar de `src/sw` (tipos de `WebWorker`). No build, além do ícone, o precache ganha o trecho de JavaScript de `features/reminders/device`, que é código do app.

#### T-008 — Permissão, registro e sincronização
- **O que:** `features/reminders/{device,marker,queries}.ts`, `ReminderSync.tsx`, escuta em `main.tsx`, `useLogout` (§5, §6.7, §6.8).
- **Dependências:** T-006, T-007. **Complexidade:** Alta.
- **Aceite:** RF-009, RN-010, RN-012, RN-013; critério 8.
- **Testes:** Vitest, com `Notification`, `PushManager` e `permissions` falsos — os quatro resultados de `activateDevice`; "Agora não" durante a espera; permissão concedida depois do prazo; cada linha da tabela de sincronização; chave VAPID trocada refaz a assinatura; sair funciona mesmo com `unsubscribe()` travado ou com erro; abrir o app não chama `requestPermission`; `localStorage` com lixo; aviso fechado ao voltar ao app; `OPEN_REMINDER` com alterações não salvas mostra o diálogo atual.

> **Ajuste na implementação (sessão 4):** a escuta de `OPEN_REMINDER` está em `features/reminders/open-reminder.ts`, chamada no módulo de `main.tsx`, para ser testável. Para a T-009 e a T-011, `device.ts` expõe `cancelActivation` ("Agora não") e `marker.ts` já tem `wasOffered`/`markOffered`; depois de `activateDevice`, atualizar com `refreshReminders`. Sair da conta durante um registro em andamento cancela o envio, para o aparelho não ir para a sessão errada. Vale também antes de o registro começar: o pedido do sistema ainda aberto (`activateDevice` devolve `dismissed`) e a espera da chave pública em `syncDevice`; o marcador fica.

> **Ajuste depois da revisão:** `cancelActivation` vale em qualquer etapa, inclusive durante a assinatura, a sincronização de um marcador `pending` e o `PUT /reminders/device` (abortado). Cada operação da fila tem prazo total de 20 s, para uma chamada travada do navegador não impedir as próximas ativações.

#### T-009 — Bloco nas configurações
- **O que:** `RemindersSection.tsx`, `FormValues` com os dois campos, envio (§4.4, §6.10).
- **Dependências:** T-008. **Complexidade:** Média.
- **Aceite:** RF-010, RN-003, RN-010; critério 6.
- **Testes:** Vitest — cada situação do aparelho; escondido sem chave pública; mudar e descartar; salvar liga e abre o pedido uma vez; no computador não abre pedido; permissão negada mantém o salvamento; ajuda das 21h30 some a partir de 20h; bloco uma única vez no celular e no desktop.

> **Ajuste na implementação (sessão 5):** o `PUT /settings` só leva `reminders_enabled` e `reminder_time` quando mudam, para uma tela desatualizada não desfazer o que o aparelho ligou; pelo mesmo motivo, o formulário acompanha os dois campos quando o servidor os muda. Salvar com o interruptor desligado chama `cancelActivation`, para um marcador `pending` não religar os lembretes na próxima abertura. A situação do aparelho vem de uma consulta (`useDevice`), invalidada também pelo `ReminderSync` depois de cada sincronização.

> **Ajuste depois da revisão:** durante o salvamento, o formulário compara os lembretes com os valores enviados, e não com os salvos antes, para não desfazer o que foi editado enquanto salvava.

#### T-010 — "Me lembre mais tarde"
- **O que:** `FirstSteps.tsx` (§4.4).
- **Dependências:** T-008. **Complexidade:** Baixa.
- **Aceite:** RF-001, RN-011; critério 1.
- **Testes:** Vitest — aparece só nas condições da §4.4; "Hoje" e "Amanhã"; não registra oferta; negada some; falha mostra o toast.

#### T-011 — Painel do fim da sessão
- **O que:** `ReminderOfferPanel.tsx`, `useReminderOffer.ts`, encaixe em `SessionSummary.tsx` e `ContinueButton.tsx` (§4.4, §6.9).
- **Dependências:** T-008. **Complexidade:** Média.
- **Aceite:** RF-002, RF-003, RF-004, RN-010, RN-011, RN-012, RN-017; critério 2.
- **Testes:** Vitest, com relógio falso — 3 s e 1,5 s; toque nos três links antes do prazo e destino seguido depois de cada resposta; sem oferta, link normal; desfazer cancela; oferta registrada uma vez, inclusive no `StrictMode`; esperando, falha, negada e expirada; título com o número da ofensiva; outro celular só uma vez por conta; foco preso no painel e devolvido ao fechar.
- **Ajuste na implementação:** o voltar do Android chega por `CloseWatcher` (o base-ui não o trata, e bloquear o histórico do router não cobre o app aberto direto na revisão); `SessionSummary` recebe `busy` para o painel não abrir com o "Desfazer" em andamento; o número da ofensiva da segunda oferta vem de `GET /progress` e, sem ele, a oferta não aparece nessa visita.
- **Ajuste na revisão:** botões, espaçamentos e avisos alinhados aos quadros `Lembretes*`; o aviso verde do Início e do fim da sessão é o mesmo componente (`ReminderConfirmation`).

### 7.6 Fase E — Documentação e produção

#### T-012 — Documentação
- **O que:** `deploy/README.md`, seção 11 "Lembretes": gerar e instalar as chaves, conferir, trocar o par, pausar, consultas (avisos por dia e tipo, aparelhos por conta sem o endpoint) e problemas comuns; seção 1.3 com o secret novo na lista dos obrigatórios; especificação do scaffolding, onde descreve o PWA; F-25 no overview e no plano de entregas.
- **Dependências:** T-005 a T-011. **Complexidade:** Baixa.
- **Aceite:** o passo a passo da T-013 pode ser seguido só pelo runbook.
- **Testes:** nenhum.

#### T-013 — Produção (operacional, do usuário)
**Antes do merge.** Sem o arquivo do secret, o `docker compose up` do deploy falha.

1. Na sua máquina, na branch da feature: `cd backend && uv run python -m app.cli generate-vapid-keys --out ~/.config/vocab/vapid-prod`. Guarde a chave pública impressa e uma cópia da privada no gerenciador de senhas. Não reutilizar o par de desenvolvimento.
2. Copiar para `/opt/vocab/deploy/secrets/vapid_private_key` e, como root: `chown deploy:deploy` e `chmod 444` (motivo na seção 1.3 do runbook).
3. Em `/opt/vocab/.env`: `VAPID_PUBLIC_KEY=<pública>` e `PUSH_TIMEOUT_SECONDS=10`. **Não** pôr `VAPID_PRIVATE_KEY`, nem vazia: ela tem precedência sobre o arquivo.

**Depois do merge:**

4. Conferir nos logs do `worker` que não há `vapid_keys_missing` nem `vapid_keys_mismatch`.
5. No Android, com o app instalado: atualizar pelo aviso, terminar uma sessão, aceitar no painel.
6. No dia seguinte, sem estudar, com o app fechado: o lembrete chega no horário, com a quantidade do Início, e abre a revisão. Conferir a logo e o ícone pequeno.
7. Com ofensiva de 2 dias ou mais: o aviso das 21h30 chega e substitui o primeiro; estudando antes, não chega.
8. App em foco na hora: não aparece. Em segundo plano e com a tela bloqueada: aparece.
9. Sair da conta: nada chega. Entrar de novo: volta sem pergunta.
10. Reiniciar o worker logo depois do horário: nenhum aviso repetido.

### 7.7 Grafo de dependências

```
T-001 ─┬─────────► T-004 ─► T-005 ─────────────┐
T-002 ─┤             ▲                          │
T-003 ─┴─────────────┘                          ├─► T-012 ─► T-013
T-001, T-002, T-003 ─► T-006 ─┐                 │
T-007 ────────────────────────┴─► T-008 ─► T-009, T-010, T-011
```

## 8. Matriz de Rastreabilidade

| Requisito | Tarefas |
|---|---|
| RF-001 | T-006, T-008, T-010 |
| RF-002 | T-006, T-008, T-011 |
| RF-003 | T-002, T-006, T-011 |
| RF-004 | T-008, T-011 |
| RF-005, RF-006, RF-007, RF-008 | T-002, T-004 |
| RF-009 | T-002, T-007, T-008 |
| RF-010 | T-006, T-009 |
| RN-001, RN-002 | T-002, T-004 |
| RN-003 | T-001, T-002, T-006, T-009 |
| RN-004, RN-005, RN-006, RN-007 | T-002, T-004 |
| RN-008, RN-009 | T-002, T-004 |
| RN-010 | T-008, T-009, T-010, T-011 |
| RN-011 | T-002, T-006, T-010, T-011 |
| RN-012 | T-006, T-008, T-011 |
| RN-013 | T-001, T-004, T-006, T-008 |
| RN-014, RN-015 | T-002, T-003, T-004 |
| RN-016 | T-005 |
| RN-017 | T-011 |
| RN-018, RN-019 | T-007 |
| §5 do FRD | T-001, T-003 |

| Critério de aceite | Tarefas |
|---|---|
| 1 | T-004, T-010 |
| 2 | T-011 |
| 3, 4, 5 | T-002, T-004 |
| 6 | T-004, T-006, T-009 |
| 7 | T-004, T-005 |
| 8 | T-004, T-006, T-008 |
| 9 | T-007, T-013 |
| 10 | T-013 |

| Edge case do FRD | Tratamento |
|---|---|
| Estuda entre o lembrete e as 21h30 | Estado lido na hora do envio e a cada nova tentativa (T-004) |
| Estuda com o aviso na tela | `ReminderSync` fecha o aviso ao abrir (T-008) |
| App aberto e em foco | `showReminder` não mostra; o servidor não sabe e não repete (T-007) |
| Os dois avisos sem leitura | `Topic` no serviço de push e `tag` no aparelho (T-003, T-007) |
| Desfaz a única nota do dia | `study_days` já perde a linha; vale para os horários ainda não decididos (T-004) |
| Inglês em uso e curso de coreano novo | Termos contados em todos os idiomas; conteúdo do idioma ativo (T-004) |
| Termos em preparação | Sem cartões nem prática: genérico (T-002, T-004) |
| Ativa às 20h, com horário em 19h | `schedule_updated_at` e `activated_at` em `due_slots` (T-002) |
| Muda o horário depois de avisado | Linha do dia já existe (T-001, T-004) |
| Permissão removida | 404/410 apaga o aparelho (T-004); `blocked` nas configurações (T-009) |
| Registro renovado | `ReminderSync` ao abrir (T-008) |
| Falha ao registrar | Painel continua aberto com a mensagem (T-011); toast nas outras telas (T-009, T-010) |
| Serviço de push fora do ar | Nova tentativa só em recusa certa (T-003, T-004) |
| iPhone com o app no Safari | Sem `PushManager`: `unsupported` (T-008) |
| Toque com alterações não salvas | Navegação pelo router (T-008) |

## 9. Riscos e Pontos de Atenção

- **Secret antes do merge.** É o passo com maior chance de derrubar o deploy (T-013).
- **Pedido de permissão no app instalado.** A documentação do Chrome não diz se o pedido que expira vale para PWA instalada. O código trata os dois casos; conferir no aparelho.
- **Entrega atrasada pelo Android.** A economia de bateria do fabricante pode segurar o aviso mesmo com `Urgency: high`. Se acontecer, a correção é liberar o app nas configurações de bateria, não reenviar.
- **Troca do service worker.** O endereço `/sw.js` e o nome do precache não mudam, então a atualização segue o caminho normal. Um erro aqui atinge o app inteiro, não só os lembretes: conferir o aviso de atualização antes do merge.
- **Domínio de push desconhecido.** Alguns navegadores Android podem usar serviço próprio. O registro falha com log do domínio; incluir na lista só depois de conferir de quem é.
- **Aviso perdido de propósito.** Queda do worker entre reservar e enviar perde aquele aviso. Não "corrigir" com reenvio (RN-015).
- **Muitos aparelhos inacessíveis.** O envio é sequencial, com 10 s por aparelho. Serve para o beta; com centenas de contas no mesmo horário, passar a enviar em paralelo.
- **Rollback.** A versão anterior não envia avisos e ignora as tabelas novas. As preferências e os aparelhos ficam para quando a versão nova voltar.

## 10. Fora do Escopo Técnico

- Tudo do §8 do FRD (computador, e-mail, horário habitual, outros fusos, painel de entrega).
- Evento `pushsubscriptionchange` no service worker: o FRD pede a renovação ao abrir o app.
- Ações na notificação ("Adiar", "Desligar").
- Limpeza de `reminder_slots`.
- Validação em iPhone.
