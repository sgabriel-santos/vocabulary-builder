# Blueprint Técnico — Contas e convites, entrega A

> Implementa a **entrega A** do [FRD](frd-accounts.md) (F-22, item 7 do Ciclo 1): convite, cadastro com senha ou Google, interesses, limites de custo, suspensão de conta e tela Ofensiva. Decisões de arquitetura: [ADR 0023](../adr/0023-invite-signup-google-identity.md) (cadastro e identidade) e [ADR 0024](../adr/0024-ai-spending-limits.md) (limites de gasto). Ambiguidades do FRD resolvidas com o usuário em 2026-12-28.
>
> São **dois PRs**: `feat/F-22-limits` (sessões 1 a 4) e `feat/F-22-signup` (sessões 5 a 9). O teste do Google no Android (T-001) vem antes do segundo.

## 1. Contexto

### 1.1 Resumo

A pessoa convidada abre um link, cria a conta em três passos (conta, idioma e nível, interesses) e já entra. O operador, pela CLI, cria convites, define quanto cada conta gasta por dia e quanto todas gastam por mês, e suspende contas. Quem usa o app deixa de ver e de mudar o limite em dólar: vê só a porcentagem do dia.

### 1.2 Fora desta entrega

E-mail, "esqueci minha senha", troca de senha, exclusão de conta e alertas (entrega B); textos legais e aceite (entrega C). O login **não** mostra "Esqueci minha senha" nem links legais.

### 1.3 O que já existe e será reaproveitado

| O quê | Onde |
|---|---|
| Sessão em cookie, token opaco com hash SHA-256 | `application/auth/{login,logout,resolve_session}.py`, `domain/auth.py`, `api/v1/auth.py` |
| Proteção CSRF por `Origin` em POST/PUT/PATCH/DELETE | `api/deps.verify_origin` |
| Limite de tentativas em memória, por IP | `core/rate_limit.py`, `api/deps.login_rate_limit` |
| Gasto do dia, limite da pessoa e filtro das filas | `application/enrichment/budget.py` (`budget_status`, `within_daily_budget`, `limit_reached`) |
| Mês de Brasília em UTC | `domain/audio.month_start_utc`; dia: `domain/enrichment.day_start_utc` |
| Configurações com valores padrão quando não há linha | `application/enrichment/settings.py`, tabela `user_settings` |
| Idiomas da conta | `application/languages/profile.py`, tabela `user_languages` |
| Fuso informado pelo aparelho | `application/time_zone.py`, `domain/time_zones.py`, `features/time-zone/` |
| CLI | `app/cli/__main__.py` |
| Aviso amarelo/vermelho/violeta | `components/feedback/Notice.tsx` (`warning`, `danger`, `info`) |
| Painel que sobe do rodapé | `features/reminders/ReminderOfferPanel.tsx` |
| Bandeiras, nomes de idiomas, níveis | `features/languages/{Flag.tsx,languages.ts}` |
| Nome do fuso ("Horário do Amazonas") | `features/time-zone/time-zone-label.ts` |

**Atenção, verificado no código:**

- **Conta sem linha em `user_settings` usa o padrão do código** (`DEFAULT_DAILY_COST_LIMIT`, US$ 0,50). Baixar o padrão para 0,20 mudaria essas contas em silêncio. A migração grava a linha antes (§2.1), e toda conta nova nasce com a sua.
- **O limite é verificado em oito lugares:** reserva do enriquecimento, da tradução, do material e do áudio (este com uma cópia da consulta), rechecagem antes de cada chamada em três desses processos, prática, áudio sugerido, reprocessar, "gerar áudio de novo" e o aviso da lista. Todos passam a usar a mesma função (§6.1).
- `password_hash` é `NOT NULL`, e `create_user` confirma a transação por dentro (`ensure_default_language`): não serve para criar conta e gastar convite juntos.
- O service worker responde a toda navegação, menos `/api/*`. O retorno do Google cai em `/api/v1/auth/google/callback` e vai para o servidor, sem mudança no service worker.

### 1.4 Stack e convenções

Python 3.14, FastAPI, SQLAlchemy 2.0 async, psycopg 3, Alembic, mypy strict, Ruff; React + TypeScript strict, TanStack Router/Query, base-ui, Tailwind v4, Vitest + MSW. Regras em `domain/` e `application/`, provedor externo só via port com fake em `tests/fakes/`, `Clock` para tempo. Código em inglês, tela em pt-BR. Nenhuma biblioteca nova: `httpx` e `google-auth` já estão no projeto.

### 1.5 Interpretações do FRD

| Ponto | Decisão |
|---|---|
| Conta com limite zero em Termos, Praticar e "gerar de novo" | Mesma mensagem do limite global, "A IA está em pausa por enquanto" (usuário, 2026-12-28) |
| E-mail do Google é de uma conta já ligada a **outro** Google | Recusa com o aviso de falha; a ligação não muda; log `google_identity_conflict` só com o id da conta (usuário, 2026-12-28) |
| Convite inválido aberto por quem já está com a sessão iniciada | Tela de convite inválido. "Você já tem uma conta" diz que o link continua valendo, então só aparece com convite válido |
| Conta suspensa e ainda não ligada, entrando pelo Google | Pede a senha primeiro; o aviso de suspensão vem depois da senha certa (RN-012, RN-023) |
| Google já ligado, com convite aberto | Entra na conta e não gasta o convite |
| Valores iniciais do passo 2 | Inglês e A1, os padrões atuais do domínio |
| "Custo médio por termo" e valores em dólar | Saem das configurações e das mensagens (RF-009 e quadros) |
| Conta criada pela CLI (`create-user`) | Continua: inglês A1, limite de US$ 0,20, sem convite de origem |

## 2. Modelos de Dados

### 2.1 Migração `0017` (PR 1)

| Tabela | Mudança | Origem |
|---|---|---|
| `user_settings` | `interest_topics` `TEXT[]` `NOT NULL DEFAULT '{}'` | RF-004, RN-008 |
| `user_settings` | padrão de `daily_cost_limit_usd` no banco: `0.50` → `0.20` | RN-009 |
| `user_settings` | **antes de mudar o padrão**, inserir linha com `0.50` para toda conta sem linha | RN-009 |
| `users` | `suspended_at` `TIMESTAMPTZ NULL` | RF-012 |
| `service_limits` (nova) | linha única com o limite global | RF-010 |
| `provider_call_logs` | índice `ix_provider_call_logs_created_at` | RN-010 |

```sql
INSERT INTO user_settings (user_id, daily_cost_limit_usd)
SELECT id, 0.50 FROM users u
WHERE NOT EXISTS (SELECT 1 FROM user_settings s WHERE s.user_id = u.id);
```

`interests` (texto livre) não muda: o texto atual continua onde está.

**`service_limits`** (`models/service_limits.py`, `ServiceLimits`):

| Coluna | Tipo | Regra |
|---|---|---|
| `id` | `SMALLINT` PK, padrão 1 | `CHECK (id = 1)`: só uma linha |
| `monthly_cost_limit_usd` | `NUMERIC(8,2) NOT NULL DEFAULT 20.00` | `CHECK >= 0` |
| `updated_at` | `TIMESTAMPTZ NOT NULL` | |

A migração insere a linha. Se ela faltar, vale o padrão do código (20,00).

**Downgrade:** desfaz tudo e volta o padrão para 0,50; as linhas inseridas ficam (equivalem ao padrão anterior).

### 2.2 Migração `0018` (PR 2)

**`users`:**

| Coluna | Tipo | Regra |
|---|---|---|
| `password_hash` | `TEXT` | passa a aceitar nulo |
| `google_sub` | `VARCHAR(255) NULL` | único; identificador do Google (RN-022) |
| `invite_id` | `UUID NULL` | FK `invites`, `ON DELETE SET NULL`; convite de origem (RF-011) |

`CHECK (password_hash IS NOT NULL OR google_sub IS NOT NULL)`, nome `has_credential`.

**`invites`** (`models/invite.py`, `Invite`):

| Coluna | Tipo | Regra |
|---|---|---|
| `id` | UUID v7 PK | |
| `token_hash` | `VARCHAR(64)` único | SHA-256 do token; o link só existe na criação (RF-001) |
| `note` | `VARCHAR(200) NULL` | só o operador vê |
| `max_accounts` | `INTEGER NOT NULL` | `CHECK >= 1` |
| `used_accounts` | `INTEGER NOT NULL DEFAULT 0` | `CHECK BETWEEN 0 AND max_accounts` |
| `expires_at` | `TIMESTAMPTZ NOT NULL` | criação + N × 24 h |
| `cancelled_at` | `TIMESTAMPTZ NULL` | |
| `created_at` | `TIMESTAMPTZ NOT NULL` | |

O uso é um contador, e não a contagem de `users.invite_id`: na entrega B, excluir a conta não devolve o uso (RN-015).

**`google_flows`** (`models/google_flow.py`, `GoogleFlow`): a ida ao Google e a identidade confirmada, até a conta existir.

| Coluna | Tipo | Regra |
|---|---|---|
| `id` | UUID v7 PK | |
| `token_hash` | `VARCHAR(64)` único | hash do token que está no cookie |
| `state` | `VARCHAR(64) NULL` | nulo depois de usado: o retorno vale uma vez |
| `nonce`, `code_verifier` | `VARCHAR(64)`, `VARCHAR(128)` | |
| `invite_id` | `UUID NULL` | FK `invites`, `ON DELETE CASCADE` |
| `return_to` | `VARCHAR(512) NULL` | caminho interno pedido antes do login |
| `google_sub`, `email` | `VARCHAR(255)`, `VARCHAR(320)`, nulos | preenchidos juntos na confirmação (`CHECK`) |
| `created_at`, `expires_at` | `TIMESTAMPTZ NOT NULL` | índice em `expires_at` |

**Downgrade:** apagaria a ligação com o Google e falharia se houvesse conta só com Google (`password_hash` volta a `NOT NULL`). A migração para com uma mensagem clara nesse caso, em vez de apagar contas.

### 2.3 Entradas

| Campo | Validação | Onde |
|---|---|---|
| Convite: prazo, contas | inteiro ≥ 1; padrões 7 e 1 | `domain/invites.py` |
| Convite: anotação | até 200, vazio vira nulo | idem |
| E-mail | `normalize_email`, formato, até 320 | `domain/auth.py` (mover `_is_valid_email` de `create_user.py`) |
| Senha | 8 a 1024 caracteres | `domain/auth.py` (mover `MIN_PASSWORD_LENGTH`) |
| Idioma, nível | `parse_language`, `CefrLevel` | `domain/languages.py` |
| Temas | só códigos da lista; repetidos caem; ordem da lista | `domain/interests.py` |
| Interesses, campo livre | até 500 (`INTERESTS_MAX`) | `domain/interests.py` |
| Limite da pessoa | 0 a 10, até 2 casas | `domain/enrichment.py` |
| Limite global | ≥ 0, até 2 casas, até 999.999,99 | idem |

## 3. Componentes e Módulos

### 3.1 Backend

| Arquivo | Papel | PR |
|---|---|---|
| `domain/interests.py` (novo) | `InterestTopic`, rótulos em inglês para a IA, validação, `interests_for_prompt` | 1 |
| `domain/ai_limits.py` (novo) | `AiBlock`, `BudgetStatus`, `usage_percent`, padrões e validação dos limites | 1 |
| `application/enrichment/budget.py` | Limite global e suspensão; `within_budget`, `ensure_budget` | 1 |
| `application/accounts/` (novo) | `suspend.py`, `limits.py`, `overview.py` (CLI) | 1 |
| `application/accounts/{invites,signup}.py` | Convites e criação da conta | 2 |
| `application/auth/open_session.py` (novo) | Extrai de `login.py` a criação da linha de sessão, **sem commit** | 2 |
| `domain/invites.py` (novo) | Situação e validação do convite | 2 |
| `domain/google_login.py` (novo) | Decisão depois da identificação (§6.6) | 2 |
| `ports/identity.py`, `adapters/identity/google.py`, `tests/fakes/identity.py` (novos) | OpenID Connect | 2 |
| `application/auth/google.py` (novo) | Iniciar, retornar, ligar | 2 |
| `api/v1/{invites,signup,google}.py` (novos) | Rotas da §4.1 | 2 |
| `cli/accounts.py` (novo) | Comandos da §4.2, registrados pelo `__main__` | 1 e 2 |

### 3.2 Frontend

| Arquivo | Papel | PR |
|---|---|---|
| `features/ai-usage/{limit-messages.ts,AiUsageCard.tsx}` (novos) | Mensagens dos limites num lugar só; cartão "Uso de IA" | 1 |
| `features/interests/{InterestPicker.tsx,topics.ts}` (novos) | Chips e campo livre, nas configurações e no passo 3 | 1 |
| `features/settings/*` | Sai o limite; entram interesses e uso; apagar `cost-limit.ts` e seu teste | 1 |
| `features/progress/StreakScreen.tsx` | Alinhamento e rodapé | 1 |
| `components/layout/AuthFrame.tsx` (novo) | Fundo violeta, logo e painel branco, hoje dentro de `routes/login.tsx` | 2 |
| `features/auth/{PasswordField,GoogleButton,google-availability}.tsx/.ts` (novos) | Campo com "mostrar senha" (extraído de `LoginForm`), botão, regra de exibição | 2 |
| `routes/{invite.$token,link-google,welcome}.tsx` (novos) | Rotas da §4.3 | 2 |
| `features/signup/*` (novo) | Passos, painéis e estados | 2 |

## 4. Interfaces

### 4.1 API (`/api/v1`)

Todo erro com código usa `ErrorResponse` (`detail.code`). O 429 é o atual, sem código.

**PR 1**

| Rota | Mudança |
|---|---|
| `POST /auth/login` | 403 `account_suspended` depois da senha certa. Senha errada: 401 de sempre |
| `GET`/`PUT /settings` | Entram `interest_topics: string[]` (no `PUT`, ausente mantém) e `ai_usage: {block, percent}`. Saem `daily_cost_limit_usd`, `spent_today_usd` e `avg_cost_per_term_usd` |
| `GET /terms` | `daily_limit_reached` → `ai_block: "daily_limit" \| "paused" \| null` |
| Rotas que recusam por limite | 409 `daily_limit_reached` ou `ai_paused`, sem valores (`spent` e `limit` saem de `ErrorInfo`) |
| `GET /progress` | Entra `time_zone` (região IANA efetiva da conta) |

`ai_usage.percent` é nulo com `block = "paused"`; com `daily_limit`, é 100.

**PR 2** (rotas públicas, menos a de interesses)

| Rota | Entrada | Saída e erros |
|---|---|---|
| `POST /invites/check` | `{token}` | 204; 404 `invite_invalid` |
| `POST /signup/email-check` | `{invite_token, email}` | 204; 404 `invite_invalid`; 409 `email_taken`; 422 `invalid_email` |
| `POST /signup` | `{invite_token, email, password, language, cefr_level, time_zone?}` | 204 + cookie de sessão; os erros acima, 422 `password_too_short` |
| `PUT /settings/interests` | `{topics, text}` | 204; 422 `too_long`, `invalid_interest_topic`. Exige sessão |
| `GET /auth/options` | — | `{google: bool}`: falso sem as credenciais |
| `POST /auth/google/start` | `{invite_token?, return_to?}` | `{authorization_url}` + cookie; 404 `invite_invalid`; 503 `google_unavailable` |
| `GET /auth/google/callback` | `code`, `state`, `error` | sempre 303 (§6.6) |
| `GET /auth/google/pending` | cookie | `{step: "link" \| "signup", email}`; 404 `google_flow_expired` |
| `POST /auth/google/link` | `{password}` | 204 + sessão; 401; 403 `account_suspended`; 404 `google_flow_expired` |
| `POST /auth/google/signup` | `{language, cefr_level, time_zone?}` | 204 + sessão; 404 `invite_invalid` ou `google_flow_expired`; 409 `email_taken` |

- Os tokens vão no corpo, e não no caminho, para não caírem no log de acesso da `api`. O link `/invite/<token>` é servido pelo `web`, que não registra acessos.
- A senha só sai do navegador na criação da conta. O passo 1 envia apenas o e-mail.
- `return_to`: mesma regra de `isSafeRedirect` (começa com `/`, sem `//`, `/\` nem `/login`), refeita no servidor. Fora da regra, é ignorado.
- **Limites de tentativas (RN-020):** `SIGNUP_RATE_LIMIT` (padrão `20/minute` por IP) cobre `invites/check`, `signup/email-check`, `signup`, `google/start` e `google/signup`, somados. `google/link` usa o mesmo contador do login, porque também adivinha senha.
- Em `api/client.ts`, incluir `/auth/google/link` em `AUTH_PATHS_WITHOUT_REDIRECT`.

**Cookie da ida ao Google:** `vocab_google_flow`, `HttpOnly`, `SameSite=Lax`, `Secure` conforme `SESSION_COOKIE_SECURE`, `Path=/api/v1/auth/google`. Valor: `<token do fluxo>` ou `<token do fluxo>.<token do convite>`. O convite viaja no cookie porque o banco só tem o hash dele, e o servidor precisa voltar para `/invite/<token>`. Antes de usá-lo num redirecionamento, validar `^[A-Za-z0-9_-]{43}$`. `Lax` basta: o retorno do Google é uma navegação GET.

### 4.2 CLI (`python -m app.cli`)

| Comando | Efeito | PR |
|---|---|---|
| `list-accounts` | E-mail, situação, limite diário, gasto do dia e do mês, convite (PR 2); no fim, total do mês e limite global | 1 |
| `set-account-limit <email> <usd>` | RF-008 | 1 |
| `set-global-limit <usd>` | RF-010 | 1 |
| `suspend-account <email>` / `reactivate-account <email>` | RF-012; idempotentes | 1 |
| `create-invite [--days 7] [--accounts 1] [--note "..."]` | Imprime o id, o prazo e o link, só desta vez | 2 |
| `list-invites` | Id, anotação, prazo, situação, usos ("2 de 5") e e-mails criados | 2 |
| `cancel-invite <id>` | RN-003; avisa se já estava esgotado, vencido ou cancelado | 2 |

E-mail ou convite inexistente: mensagem no stderr e código 1. Datas no horário de Brasília. O link usa `Settings.public_base_url`: `https://<APP_DOMAIN>` em produção, `http://localhost:5173` em desenvolvimento.

### 4.3 Rotas do app (PR 2)

| Rota | Conteúdo |
|---|---|
| `/login?google=failed\|suspended\|no_invite` | Login com o aviso correspondente |
| `/invite/$token` | Passos 1 e 2, convite inválido e "já tem uma conta" |
| `/link-google` | Senha para ligar o Google |
| `/welcome` | Passo 3, com sessão e sem a navegação do app |

### 4.4 Configuração

| Variável | Padrão | Onde |
|---|---|---|
| `SIGNUP_RATE_LIMIT` | `20/minute` | `.env` |
| `GOOGLE_CLIENT_ID` | vazio | `.env`; não é segredo |
| `GOOGLE_CLIENT_SECRET` | vazio | dev: `.env`; produção: `/run/secrets/google_client_secret`, só na `api` |
| `GOOGLE_TIMEOUT_SECONDS` | `10` | `.env` |

Vazio conta como ausente (`_empty_as_none`). Sem as duas credenciais, o Google fica desligado, `GET /auth/options` devolve falso e o resto funciona; a `api` registra `google_login_disabled` ao iniciar. Assim, esvaziar `GOOGLE_CLIENT_ID` também desliga o botão em produção. O limite global **não** é variável: fica no banco (ADR 0024).

### 4.5 Telas: medidas e textos

Copiados dos quadros aprovados `Contas*` e `DesktopContas*`. Cores pelos tokens que já existem:

| Quadro | Token |
|---|---|
| `#5B4BDB` / sombra `#3F31B0` | `primary` / `primary-strong` |
| `#ECE9FF` | `secondary` |
| `#22184F` / `#5E5A78` | `foreground` / `muted-foreground` |
| `#F7F7FB` / `#E3E1F0` / `#E9E7F5` | `background` / `border` / `muted` |
| `#FFE08A` (termo na frase) | `highlight` |
| `#FFF3D6` + `#9A5B00` | `Notice` `warning` |
| `#FBE3E6` + `#B42335` | `Notice` `danger`; `#B42335` em borda e erro de campo |
| `#D93A4A` (barra em 100%) | `danger` |
| `#C9C5DE` (chip e botão do Google) | sem token: criar `--border-strong` |

#### Moldura (`AuthFrame`)

| | Celular | Desktop (`lg`) |
|---|---|---|
| Login, convite inválido, já tem conta, ligar o Google | Logo de 132 px, "nexo" 44 px, "nexus · 넥소" 14 px; painel branco embaixo | Metade violeta com logo e "nexo" 72 px; metade branca com o conteúdo centralizado |
| Passos 1 a 3 | Faixa `padding 14px 20px` com logo de 48 px e "nexo" 26 px à esquerda (intervalo 6 px); o painel ocupa o resto e a página rola | Igual ao login |

Painel: cantos de 28 px em cima, `padding 28px 20px 32px`, intervalo de 18 px. No desktop, conteúdo com até 380 px (**460 px no passo 3**). Título: 24 px (32 px no desktop), fonte de título, negrito. "Passo N de 3": 14 px, negrito, `primary`, 6 px acima do título. Campos com 52 px, fundo `background`, raio 14 px. Botão principal com 52 px (`size="lg"`).

#### Login

Título "Entrar", campos atuais, botão "Entrar", divisória "ou", botão do Google e, por último, centralizado em 14 px: **"O Nexo está em beta, só para convidados."**

Avisos acima do campo de e-mail:

| Situação | Tom | Título | Texto |
|---|---|---|---|
| Google falhou, cancelado ou em conflito | `danger` | Não foi possível entrar com o Google | Tente de novo ou use sua senha. |
| Conta suspensa | `danger` | Sua conta está suspensa | Fale com quem convidou você. |
| Google sem convite | `info` | Peça um convite para criar sua conta | O Nexo está em beta, só para convidados. |

Com o aviso `info`, a frase do rodapé sai, porque repetiria o texto (quadro `ContasGoogleSemConvite`). Sem o botão do Google, a divisória também sai.

**Botão do Google:** 52 px, fundo branco, borda de 1 px `border-strong`, raio 14 px, texto 16 px peso 600 "Continuar com o Google", logo "G" colorido de 20 px, intervalo de 10 px. O SVG do "G" (`viewBox 0 0 48 48`):

```html
<path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/>
<path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/>
<path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/>
<path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/>
```

#### Telas curtas (título, texto de 16 px em `muted-foreground`, botão)

| Tela | Título | Texto | Botão |
|---|---|---|---|
| Convite inválido | Este convite não vale mais | Peça um novo a quem convidou você. | "Já tenho conta" (contorno de 2 px) → `/login` |
| Já com sessão | Você já tem uma conta | Este convite é para quem ainda não usa o Nexo. O link continua valendo para outra pessoa. | "Ir para o início" → `/` |

#### Ligar o Google

Título "Você já tem uma conta"; texto "Digite sua senha do Nexo só desta vez. Depois, é só entrar com o Google."; caixa (`background`, raio 14 px, `padding 12px 14px`) com o "G" de 20 px, "Conta do Google" (13 px) e o e-mail (15 px, negrito); campo "Senha"; "Entrar"; "Voltar" (sem fundo, 48 px, `primary`, 16 px) → `/login`. Senha errada: erro no campo, "Senha incorreta. Tente de novo."

#### Passo 1: "Criar conta"

Ordem: botão do Google, divisória "ou com e-mail e senha", E-mail, Senha com a ajuda "8 caracteres ou mais." (13 px), "Continuar", "Já tem conta? **Entrar**" (centralizado, 14 px, link → `/login`). Sem o botão do Google, a divisória sai.

Erro de campo: borda de 2 px `destructive` e texto de 14 px abaixo, no lugar da ajuda. Os dois podem aparecer juntos:

- "Este e-mail já tem uma conta. **Entrar**" (link)
- "Use 8 caracteres ou mais."
- E-mail recusado pelo servidor: "Confira o e-mail."

#### Passo 2: "O que você vai estudar?"

- **Idioma** (14 px, negrito): `radiogroup` com duas colunas, intervalo de 10 px. Cartões de 56 px, raio 14 px, bandeira 24×16, nome 16 px negrito. Escolhido: borda de 2 px `primary`, fundo `secondary` e ✓ de 20 px à direita. Abaixo: "Você pode adicionar outros idiomas depois."
- **Seu nível**: "Ajusta as explicações e as frases dos seus termos. **Saiba mais**". Lista única com borda e raio 14 px, linhas de no mínimo 58 px (`padding 8px 14px`, intervalo 12 px) separadas por 1 px: código (26 px de largura, fonte de título, 16 px, `primary`), nome (15 px, negrito) e explicação (14 px). A escolhida tem fundo `secondary` e ✓. Abaixo: "Dá para mudar o nível depois."
- Botão "Criar conta".

| Nível | Nome | Explicação |
|---|---|---|
| A1 | Iniciante | Estou começando agora. |
| A2 | Básico | Entendo frases simples. |
| B1 | Intermediário | Converso sobre assuntos conhecidos. |
| B2 | Intermediário avançado | Acompanho séries e notícias. |
| C1 | Avançado | Falo com facilidade sobre quase tudo. |
| C2 | Proficiente | Entendo praticamente tudo. |

#### Passo 3: "Do que você gosta?"

Texto "Escolha temas para as suas frases de exemplo. **Saiba mais**"; chips; "Algo mais?" com área de 2 linhas, exemplo "Ex.: Fórmula 1, fotografia, k-dramas" e contador "0/500" (12 px, à direita); "Continuar" e "Pular" (sem fundo, 48 px).

**Chips:** 44 px, `padding 0 14px`, formato pílula, 15 px peso 600, intervalo de 8 px, com quebra de linha. Escolhido: fundo `primary`, texto branco e ✓ de 16 px antes do nome. Livre: fundo branco, borda `border-strong`. São `<button aria-pressed>` num grupo "Temas".

#### Painéis "Saiba mais"

No celular, sobem do rodapé (cantos de 28 px em cima, largura total); no desktop, centralizados com 460 px e raio de 24 px. Fundo escurecido em 50% de `foreground`. `padding 24px 20px 28px`, intervalo de 16 px. Título de 22 px, botão "Entendi". Fecham também por Esc, toque fora e voltar do Android (`CloseWatcher`, como no painel dos lembretes). Exemplos numa caixa `background` (raio 14 px, `padding 14px`): rótulo de 13 px em negrito (o segundo em `primary`), frase de 16 px com `lang` e o termo em `<mark>` `highlight`, tradução de 14 px.

**"O que o nível muda":** bloco "Explicação dos termos" ("**A1 e A2:** em português." / "**B1 em diante:** no idioma que você estuda."), bloco "Frases de exemplo" e, no fim, "Você pode adicionar qualquer termo, seja qual for o seu nível."

| | Inglês | Coreano (texto novo) |
|---|---|---|
| No A2 | I **look forward to** the party. — Mal posso esperar pela festa. | 파티가 **기대돼요**. — Mal posso esperar pela festa. |
| No C1 | I **look forward to** hearing your thoughts on the proposal. — Aguardo sua opinião sobre a proposta. | 제안서에 대해 어떤 의견을 주실지 **기대돼요**. — Aguardo sua opinião sobre a proposta. |

**"O que os interesses mudam":** "O mesmo termo ganha frases sobre o que você gosta:", os exemplos e "O tema só entra quando combina com o termo. Dá para mudar os interesses depois."

| | Inglês | Coreano |
|---|---|---|
| Sem interesses | I **look forward to** the weekend. — Mal posso esperar pelo fim de semana. | 주말이 **기대돼요**. — Mal posso esperar pelo fim de semana. |
| Com Viagens | I **look forward to** our trip to Lisbon. — Mal posso esperar pela nossa viagem a Lisboa. | 부산 여행이 **기대돼요**. — Mal posso esperar pela viagem a Busan. |

#### Configurações

- **Interesses:** título, "Temas das suas frases de exemplo. A mudança vale para frases novas." (14 px), chips e campo livre com fundo branco. Mesmo lugar de hoje.
- **Uso de IA:** sai o campo do limite. Linha "**Uso de IA hoje**" e a porcentagem (15 px), barra de 10 px e texto de 13 px:

| Situação | Porcentagem e barra | Texto |
|---|---|---|
| Normal | sim, `primary` | A IA prepara seus termos, os áudios e a avaliação das frases. O uso zera todo dia. |
| Limite da pessoa | 100%, barra `danger` | Você atingiu o limite diário de uso da IA. Seus termos novos ficam prontos a partir de amanhã. |
| Limite global ou limite zero | não; a linha vira "**IA em pausa**" | Seus termos estão guardados e as revisões continuam. |

#### Avisos de limite (`Notice` `warning`)

| Onde | `daily_limit`: "Você atingiu o limite diário de uso da IA" | `paused`: "A IA está em pausa por enquanto" |
|---|---|---|
| Termos | Seus termos novos ficam prontos a partir de amanhã. + botão "Ver uso" → `/settings#ai` | Seus termos estão guardados e as revisões continuam. (sem botão) |
| Praticar, entre a frase e "Enviar" | A prática volta amanhã. | A prática volta em breve. |
| Gerar de novo (termo, falhas e áudio) | Tente de novo amanhã. | Tente de novo mais tarde. |

"Gerar de novo" hoje avisa por toast. Continua toast, agora `toast.warning` com título e descrição e as cores do aviso amarelo.

#### Ofensiva

Os cartões "Recorde" e "Total estudado" ganham `flex flex-col justify-center`, para o conteúdo ficar centralizado quando o vizinho é mais alto. Rodapé: "Uma revisão ou uma prática já marca o dia, em qualquer idioma. O dia vira à meia-noite no horário do Amazonas." É `timeZoneLabel(time_zone)` com a inicial minúscula. Sem nome de fuso (`null`), termina em "à meia-noite."

## 5. Gestão de Estado

### 5.1 Convite

A situação é calculada, não gravada: `cancelled_at` → cancelado; `used_accounts = max_accounts` → esgotado; `expires_at <= agora` → vencido; senão, válido. Para a pessoa, tudo o que não é válido, inclusive inexistente, dá `invite_invalid` (RN-004).

### 5.2 Conta

`suspended_at` nulo é ativa. Suspender grava a data e apaga as sessões na mesma transação; a exclusão em cascata remove também os aparelhos dos lembretes. Reativar limpa a data e apaga sessões que um login simultâneo tenha criado.

Quatro barreiras, porque um login ou um processamento pode estar em curso:

| Ponto | Efeito |
|---|---|
| `resolve_session` | Sessão de conta suspensa é inválida, exista ou não a linha |
| `login`, `google/callback`, `google/link` | Não abrem sessão |
| `within_budget` | As filas do worker pulam a conta |
| `_load_schedules` dos lembretes | Filtra `User.suspended_at IS NULL` |

Preferências, fila e dados ficam como estão. Uma chamada de IA já em curso termina.

### 5.3 Entre os passos do cadastro

| Dado | Onde fica | Se a página recarregar |
|---|---|---|
| E-mail e senha do passo 1 | Só na memória da página (estado do React). Nunca em `sessionStorage`, URL ou servidor | Volta ao passo 1 |
| Identidade confirmada pelo Google | `google_flows`, com o token no cookie `HttpOnly` | Continua no passo 2, por 30 minutos |
| Idioma e nível | Memória da página | Volta aos padrões |

Nada disso cria conta nem gasta convite. O passo fica no parâmetro `?step=2`, para o voltar do Android ir ao passo 1; `?step=2` sem dados em memória nem identidade do Google mostra o passo 1.

### 5.4 Fluxo do Google

```
start ──► aguardando (10 min) ──callback──► confirmado (30 min) ──► conta criada ou ligada (linha apagada)
                    └─ erro, state errado ou vencido ─► linha apagada
```

- O `state` é apagado, com commit, **antes** da troca do código: repetir a URL de retorno não faz nada.
- Ao confirmar, o token do cookie é trocado por um novo.
- Cada `start` apaga as linhas vencidas. Não precisa de tarefa de limpeza.
- Dois fluxos em abas diferentes: vale o último; o outro volta como falha.

## 6. Lógica de Negócio

### 6.1 Limites de gasto (RN-009 a RN-011)

```python
class AiBlock(StrEnum):
    DAILY_LIMIT = "daily_limit"
    PAUSED = "paused"            # limite global, ou limite zero da pessoa

@dataclass(frozen=True)
class BudgetStatus:
    spent: Decimal; limit: Decimal; month_spent: Decimal; month_limit: Decimal

    @property
    def block(self) -> AiBlock | None:
        if self.month_spent >= self.month_limit or self.limit == 0:
            return AiBlock.PAUSED        # o global vence quando os dois estão atingidos
        if self.spent >= self.limit:
            return AiBlock.DAILY_LIMIT
        return None
```

- `month_spent` soma `estimated_cost_usd` de **todas** as contas desde `month_start_utc(now)`; `spent`, da pessoa desde `day_start_utc(now)`. Os dois em Brasília.
- `usage_percent`: nulo se `PAUSED`; 100 se `DAILY_LIMIT`; senão, `floor(spent / limit * 100)`.

**Worker:** `within_budget(user_id, now)` substitui `within_daily_budget` nas quatro reservas, inclusive na do áudio, que tem cópia própria. É a condição atual **e** `soma do mês < limite global` **e** conta não suspensa. As subconsultas do mês não dependem da linha, então o Postgres as calcula uma vez por consulta. As rechecagens antes de cada chamada usam `budget_status(...).block`.

**API:** `ensure_budget(db, user_id, now)` levanta `AiBlocked(block)` e substitui as verificações repetidas de `submit.py`, `reprocess.py` e `retry.py`. `suggestion_audio.py` continua com `limit_reached`, que passa a incluir o global.

**Volta sozinha:** nada é gravado ao atingir um limite. Virar o dia ou o mês, ou aumentar o limite, faz a próxima volta do worker (5 s) reservar de novo. API e worker leem do banco a cada verificação, sem reiniciar.

**Folga aceita (FRD §7):** cada chamada em curso termina. Com o worker sequencial, o excesso é de uma chamada dele mais as avaliações simultâneas da prática, cerca de US$ 0,002 cada.

A trava da franquia de áudio não muda. Dentro da franquia o áudio custa zero, mas espera junto quando um limite é atingido, como hoje.

### 6.2 Interesses (RN-007, RN-008)

| Código | Tela | Para a IA |
|---|---|---|
| `travel` | Viagens | travel |
| `technology` | Tecnologia | technology |
| `work` | Trabalho | work |
| `studies` | Estudos | studies |
| `movies_series` | Séries e filmes | movies and TV series |
| `music` | Música | music |
| `books` | Livros | books |
| `games` | Jogos | games |
| `sports` | Esportes | sports |
| `cooking` | Culinária | cooking |
| `health` | Saúde | health |
| `nature` | Natureza | nature |
| `animals` | Animais | animals |
| `art` | Arte | art |
| `fashion` | Moda | fashion |
| `news` | Notícias | news |
| `family` | Família | family |
| `science` | Ciência | science |

```python
def interests_for_prompt(topics, text) -> str | None:
    parts = [PROMPT_LABELS[t] for t in InterestTopic if t in topics]
    if text: parts.append(text)
    return ", ".join(parts) or None
```

Entra no lugar de `settings.interests` em `enrichment/process.py` e `exercises/process.py`. A linha `Learner interests:` do prompt continua igual, então **a versão dos prompts não muda** e nada é refeito. Quem não escolher temas gera exatamente o prompt de hoje.

### 6.3 Convite (RF-001, RN-001 a RN-004)

Token `secrets.token_urlsafe(32)` (43 caracteres), hash com `hash_session_token` (renomear para `hash_token`). `check_invite` só lê: abrir o link ou gerar a prévia numa conversa não altera nada.

### 6.4 Criar a conta e gastar o convite (RF-003, RN-002, RN-005, critério 1)

```python
async def create_account(db, clock, *, invite, credential, email, language, level, time_zone, ttl):
    # O hash da senha já foi calculado: nada lento dentro da transação.
    invite_id = UPDATE invites SET used_accounts = used_accounts + 1
                WHERE <token_hash ou id> AND cancelled_at IS NULL
                  AND expires_at > :now AND used_accounts < max_accounts
                RETURNING id
    if invite_id is None: rollback; raise InviteInvalid

    user_id = INSERT INTO users (email, password_hash, google_sub, time_zone, invite_id)
              ON CONFLICT DO NOTHING RETURNING id
    if user_id is None: rollback; raise EmailTaken      # o uso volta junto

    INSERT user_languages (language, level, padrões, active = true)
    INSERT user_settings (daily_cost_limit_usd = 0.20)
    sessão = open_session(...)
    DELETE google_flows do fluxo, se houver
    commit
```

**Por que resolve a disputa:** o `UPDATE` trava a linha do convite. O segundo cadastro espera o primeiro confirmar, reavalia `used_accounts < max_accounts` com o valor novo e não acha linha. O `CHECK` do banco é a segunda barreira. Se o primeiro falhar, o uso volta e o segundo prossegue. O mesmo vale para um cancelamento simultâneo.

- Fuso: aceito só se `is_known_time_zone`; senão nulo, e o `TimeZoneSync` informa ao abrir o app.
- A CLI `create-user` usa a mesma função interna, sem convite nem sessão, com inglês A1.
- Log `account_created` com id, método (`password`/`google`) e id do convite, sem e-mail.

### 6.5 Login (RF-012, RN-012)

Conta sem senha (só Google) é tratada como e-mail inexistente: verifica contra o hash descartável e responde 401, no mesmo tempo. Senha certa em conta suspensa: `AccountSuspended`, sem sessão.

### 6.6 Google (RF-019 a RF-021, RN-022, RN-023)

**Port:** `GoogleIdentityProvider` com `authorization_url(state, nonce, code_challenge) -> str` e `exchange(code, code_verifier, nonce) -> GoogleIdentity(sub, email)`, que levanta `IdentityError(code)`.

**Adapter** (`httpx`, tempo limite de 10 s, sem retentativa):

- Autorização: `https://accounts.google.com/o/oauth2/v2/auth` com `response_type=code`, `scope=openid email`, `prompt=select_account`, `state`, `nonce` e PKCE (`code_challenge_method=S256`).
- Troca: `POST https://oauth2.googleapis.com/token` com o segredo e o `code_verifier`.
- `redirect_uri`: `<public_base_url>/api/v1/auth/google/callback`, idêntico ao do console. Em desenvolvimento, `http://localhost:5173/...`, pelo proxy do Vite.
- ID token: `google.auth.jwt.decode(token, verify=False)` e conferência própria de `iss` (`https://accounts.google.com` ou `accounts.google.com`), `aud` igual ao client ID, `exp` (60 s de tolerância), `nonce`, `email_verified is True` e `sub` com até 255 caracteres. A assinatura não é verificada porque o token vem direto do Google, por HTTPS e com o segredo, caso em que [a documentação dispensa](https://developers.google.com/identity/openid-connect/openid-connect). O token não sai do adapter.
- Nada do retorno do Google (código, tokens, e-mail) vai para o log; só o código do erro.

**Retorno:**

```python
flow = linha pelo cookie, com state igual ao recebido (compare_digest), não vencida
if flow is None: falha
apaga o state; commit
if error ou sem code: falha
identity = await provider.exchange(...)          # fora de transação

user = conta com google_sub == identity.sub
if user:            suspensa → SUSPENDED; senão abre sessão → LOGGED_IN
user = conta com e-mail == identity.email
if user e user.google_sub: conflito → falha
if user:            grava a identidade no fluxo → LINK
if flow.invite_id:  convite válido? grava a identidade → SIGNUP; senão → INVITE_INVALID
                    → NO_INVITE
```

| Resultado | Redirecionamento (303) |
|---|---|
| `LOGGED_IN` | `return_to` ou `/` |
| `SUSPENDED` | `/login?google=suspended` |
| `LINK` | `/link-google` |
| `SIGNUP` | `/invite/<token>?google=ok&step=2` |
| `INVITE_INVALID` | `/invite/<token>` |
| `NO_INVITE` | `/login?google=no_invite` |
| Falha | `/invite/<token>?google=failed` se veio do convite; senão `/login?google=failed` |

**Ligar:** conta do e-mail ainda sem `google_sub`; verifica a senha; suspensa → 403 sem ligar; grava `google_sub`, apaga o fluxo e abre a sessão. As outras sessões continuam. O e-mail da conta nunca muda pelo do Google.

### 6.7 Quando mostrar o botão do Google (critério 11)

```ts
// Resultado da T-001 (2026-12-28).
const WORKS_INSTALLED = { android: true, desktop: true };
visível = options.google && (!instalado || WORKS_INSTALLED[plataforma])
```

`instalado` = `matchMedia("(display-mode: standalone)")`. iPhone instalado: nunca (ADR 0003). O botão chama `start` e faz `window.location.assign`. Ao voltar pelo histórico (`pageshow` com `persisted`), sai do estado de espera.

### 6.8 Página do convite

1. `POST /invites/check` e `GET /auth/me` em paralelo. Falha de rede: `ErrorState` com nova tentativa, nunca "convite inválido".
2. Convite inválido → tela de convite inválido. Válido e com sessão → "Você já tem uma conta".
3. `?google=ok` → `GET /auth/google/pending`: passo 2 com a identidade; 404 → passo 1 com o aviso de falha.
4. Passo 1, "Continuar": valida a senha localmente **e** consulta o e-mail, para mostrar os dois erros juntos.
5. Passo 2, "Criar conta": `POST /signup` ou `/auth/google/signup`.

| Resposta | O que acontece |
|---|---|
| 204 | Limpa o cache do Query, carrega o passo 3 e vai para `/welcome` com `replace` |
| `invite_invalid` | Tela de convite inválido |
| `email_taken` | Passo 1 com o erro no e-mail |
| `google_flow_expired` | Passo 1 com o aviso de falha do Google |
| Outro erro | Aviso `danger` acima do botão: "Não foi possível criar a conta" / "Tente de novo."; dados mantidos |

No passo 1, o aviso de falha do Google diz "Tente de novo ou use e-mail e senha.", porque ali ainda não há senha.

`/welcome` lê o idioma ativo de `GET /languages` para os exemplos. "Continuar" grava e vai à tela final (`/welcome?done=true`); sem nada escolhido, age como "Pular". Falha ao gravar mantém a tela com o aviso. Fechar o app aqui não perde nada: a conta já existe.

## 7. Tarefas de Implementação

### 7.1 Sessões de desenvolvimento

| Sessão | Tarefas | Entrega | Leitura inicial | Modo |
|---|---|---|---|---|
| — | T-001 | Resultado do Google no app instalado | T-001 | manual |
| **PR 1** | | | | |
| 1 | T-002, T-003 | Dois limites valendo no worker e na API | §1.3, §2.1, §6.1; `enrichment/{budget,process,reprocess}.py`, `audio/{process,retry}.py`, `practice/submit.py`, `api/v1/errors.py` | autônoma |
| 2 | T-004, T-005 | Suspensão e comandos da CLI | §4.2, §5.2, §6.5; `auth/*.py`, `reminders/dispatch.py` (`_load_schedules`), `cli/__main__.py` | autônoma |
| 3 | T-006, T-007 | Contrato do PR 1; Ofensiva e login suspenso | §4.1 (PR 1), §4.5 (Login, Ofensiva), §6.2; `settings*.py`, `StreakScreen.tsx`, `LoginForm.tsx` | autônoma |
| 4 | T-008, T-009, T-010 | Avisos, configurações e documentação | §4.5 (Configurações, Avisos, chips), §6.2; `SettingsForm.tsx`, `form-values.ts`, `error-messages.ts`, `TermList.tsx`, `AttemptForm.tsx` | autônoma |
| — | T-011 | PR 1 em produção | T-011 | operacional |
| **PR 2** | | | | |
| 5 | T-012, T-013 | Tabelas, configuração e convites pela CLI | §2.2, §4.2, §4.4, §5.1, §6.3; `core/config.py`, `cli/accounts.py` | autônoma |
| 6 | T-014, T-015 | Conta criada com convite; provedor Google com fake | §5.3, §6.4, §6.6 (port e adapter); `auth/{create_user,login}.py`, `adapters/tts/google_cloud.py` | autônoma |
| 7 | T-016, T-017 | Fluxo do Google e contrato do PR 2 | §4.1 (PR 2), §5.4, §6.5, §6.6; `api/deps.py`, `api/v1/auth.py`, `test_isolation.py` | autônoma |
| 8 | T-018, T-019, T-020 | Login novo, ligação do Google e passo 3 | §4.3, §4.5 (Moldura a Ligar o Google, Passo 3, Painéis), §6.7; `routes/login.tsx`, `ReminderOfferPanel.tsx` | autônoma |
| 9 | T-021, T-022 | Cadastro completo e documentação | §4.5 (Telas curtas, Passos 1 e 2, Painéis), §5.3, §6.8 | autônoma |
| — | T-023 | Segredo na VPS, PR 2, validação | T-023 | operacional |

**Por que dois PRs (recomendado):** o primeiro não depende do Google nem de segredo novo, já serve às contas atuais e coloca a proteção de gasto em produção antes de existir convite. O segundo concentra login e cadastro, que pedem revisão mais atenta.

**Execução autônoma** (blueprint commitado, branch criada, árvore limpa):

```
# PR 1, branch feat/F-22-limits, a partir de docs/F-22-accounts
/blueprint-sessions docs/accounts/blueprint-accounts.md 1 2 3 4 --fix-medium

# PR 2, branch feat/F-22-signup, a partir da main com o PR 1, depois da T-001
/blueprint-sessions docs/accounts/blueprint-accounts.md 5 6 7 --fix-medium --opus
/blueprint-sessions docs/accounts/blueprint-accounts.md 8 9 --fix-medium
```

`--fix-medium` pelo risco em login e dinheiro. `--opus` só nas sessões 5 a 7 (concorrência e identidade); sem ele funciona, com mais risco de retrabalho.

**Abertura manual:** "Implemente a sessão *N* do blueprint `docs/accounts/blueprint-accounts.md` (T-xxx) com a skill feature-development."

**Encerramento de toda sessão:** `just lint`, `just typecheck` e `just test` verdes, sem drift do client; a partir da sessão 3, também `just build-frontend`; commit; desvios no corpo do commit e numa nota "Ajuste na implementação" na tarefa. Sessões 1 e 5 criam migração: rodar `just migrate` no banco local.

**Checagens manuais (não impedem as sessões):**

| Depois da sessão | Conferir |
|---|---|
| 2 | `suspend-account` numa conta de teste derruba a sessão aberta |
| 4 | Configurações, avisos e Ofensiva no celular e no desktop, contra os quadros |
| 7 | Google em `localhost:5173`, com as credenciais de desenvolvimento no `.env` |
| 9 | Cadastro completo com senha e com Google; voltar do Android no passo 2; coreano nos painéis |

### 7.2 Fase 0 — Teste do Google no Android

#### T-001 — O login do Google volta para o app instalado? (manual, do usuário)

**Por quê:** [a documentação do Chrome](https://web.dev/learn/pwa/windows) descreve esse fluxo: a página do Google abre num navegador interno, que fecha ao voltar para um endereço do app. Mas ela não garante o comportamento no Android nem diz se os cookies são compartilhados ali. O teste usa um app mínimo num subdomínio temporário, sem tocar no Nexo.

**A. Console do Google** (cerca de 15 minutos)

1. Em `console.cloud.google.com`, crie o projeto **Nexo Login**, separado do projeto do Gemini e do áudio. Não precisa de faturamento.
2. **Google Auth Platform → Get started.** Nome do app: Nexo. E-mail de suporte e de contato: o seu. Público: **External**.
3. **Audience:** deixe em **Testing**. Não cadastre usuários de teste: com só `openid` e `email`, [não é preciso, não há aviso e a autorização não expira](https://support.google.com/cloud/answer/15549945?hl=en).
4. **Data Access → Add or remove scopes:** marque só `openid` e `.../auth/userinfo.email`.
5. **Clients → Create client**, tipo **Web application**, duas vezes:

   | Cliente | Authorized redirect URIs |
   |---|---|
   | Nexo produção | `https://nexo.gbs-software.com.br/api/v1/auth/google/callback` |
   | Nexo desenvolvimento | `http://localhost:5173/api/v1/auth/google/callback` e `https://nexo-teste.gbs-software.com.br/callback` |

   Deixe "Authorized JavaScript origins" vazio.
6. **Guarde o client ID e o secret dos dois no gerenciador de senhas agora:** o secret [só aparece na criação](https://support.google.com/cloud/answer/15549257?hl=en). Mudanças no console levam de 5 minutos a algumas horas para valer.

**B. VPS**

1. DNS: registro `A` `nexo-teste` → IP da VPS.
2. Como root, crie `/srv/nexo-teste/` com os dois arquivos abaixo. No `index.html`, troque `COLE_AQUI_O_CLIENT_ID` pelo client ID de **desenvolvimento** (não é segredo; o secret não é usado).

`index.html`:

```html
<!doctype html>
<html lang="pt-BR">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Teste Nexo</title>
<link rel="manifest" href="/app.webmanifest">
<style>body{font:18px sans-serif;padding:24px}button{font:inherit;padding:14px 20px}</style>
<h1>Teste do Google</h1>
<p id="modo"></p>
<button id="ir">Continuar com o Google</button>
<pre id="fim"></pre>
<script>
  const CLIENT_ID = "COLE_AQUI_O_CLIENT_ID";
  const standalone = matchMedia("(display-mode: standalone)").matches;
  modo.textContent = standalone ? "Aberto como APP" : "Aberto no NAVEGADOR";
  ir.onclick = async () => {
    document.cookie = "ida=ok; Path=/; Max-Age=600; Secure; SameSite=Lax";
    await fetch("/visto"); // o app também faz uma chamada antes de sair
    location.assign("https://accounts.google.com/o/oauth2/v2/auth?" + new URLSearchParams({
      client_id: CLIENT_ID, response_type: "code", scope: "openid email",
      redirect_uri: location.origin + "/callback", state: "teste", prompt: "select_account",
    }));
  };
  if (location.search.includes("volta")) fetch("/visto").then((r) => r.text()).then((t) => {
    fim.textContent = [
      "VOLTOU como " + (standalone ? "APP" : "NAVEGADOR"),
      "cookie da ida: " + (document.cookie.includes("ida=ok") ? "ok" : "PERDIDO"),
      "cookie da volta: " + (t === "ok" ? "ok" : "PERDIDO"),
      "erro do Google: " + (new URLSearchParams(location.search).get("erro") || "nenhum"),
    ].join("\n");
  });
</script>
</html>
```

`app.webmanifest`:

```json
{
  "name": "Teste Nexo", "short_name": "Teste Nexo", "lang": "pt-BR",
  "display": "standalone", "start_url": "/", "scope": "/",
  "icons": [
    { "src": "https://nexo.gbs-software.com.br/pwa-192x192.png", "sizes": "192x192", "type": "image/png" },
    { "src": "https://nexo.gbs-software.com.br/pwa-512x512.png", "sizes": "512x512", "type": "image/png" }
  ]
}
```

3. Acrescente ao `/etc/caddy/Caddyfile` (o `*` no `redir` é necessário: sem ele, o Caddy lê o destino como filtro de caminho):

```caddy
nexo-teste.gbs-software.com.br {
	root * /srv/nexo-teste
	header Cache-Control "no-store"
	handle /callback {
		header Set-Cookie "volta=ok; Path=/; Max-Age=600; HttpOnly; Secure; SameSite=Lax"
		redir * /?volta=1&erro={query.error} 303
	}
	handle /visto {
		respond "{cookie.volta}"
	}
	handle {
		file_server
	}
}
```

4. `chmod -R a+rX /srv/nexo-teste`, depois `caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile && systemctl reload caddy`.

**C. No Android** (Chrome)

1. Abra `https://nexo-teste.gbs-software.com.br`, menu ⋮ → **Instalar app** (não "criar atalho"). Abra pelo ícone: a tela deve dizer "Aberto como APP".
2. Toque em "Continuar com o Google" e anote o resultado:

| # | Cenário | Passa se |
|---|---|---|
| 1 | Escolher uma conta | "VOLTOU como APP" e os dois cookies "ok" |
| 2 | Repetir com o app fechado e reaberto antes | Igual ao 1 |
| 3 | Na tela do Google, tocar em voltar ou no X | O app continua utilizável e o botão funciona de novo |
| 4 | Se houver outro Android disponível (a outra usuária), repetir o 1 | Igual ao 1 |

3. Repita o cenário 1 no computador, com o app instalado pelo Chrome.

**D. Resultado**

| Resultado | Consequência |
|---|---|
| 1 a 3 passam (e o 4, se feito) | `WORKS_INSTALLED.android = true` |
| Volta no navegador, perde cookie ou trava | `android = false`: o botão só aparece no navegador. O resto não muda |
| Computador passa / não passa | `desktop = true` / `false` |

> **Resultado do teste (2026-12-28):** passou nos cenários 1 a 3 e no computador, sempre "VOLTOU como APP" com os dois cookies "ok". O cenário 4 (outro Android) não foi feito. Android 15 com Chrome 159.0.8154.112; computador com Chrome 159.0.8154.113. Portanto, `WORKS_INSTALLED = { android: true, desktop: true }`. O ambiente de teste já foi removido.

Anote o resultado, a versão do Android e a do Chrome aqui, numa nota "Resultado do teste". Depois, remova o bloco do Caddy, `/srv/nexo-teste`, o registro DNS, a URI `nexo-teste` do cliente e o app de teste do celular.

- **Aceite:** critério 11 do FRD. **Dependências:** nenhuma.

### 7.3 Fase A — Limites e interesses (PR 1)

#### T-002 — Migração `0017` e modelos
- **O que:** §2.1; `UserSettings.interest_topics`, `User.suspended_at`, `ServiceLimits`; padrão de 0,20 em `DEFAULT_DAILY_COST_LIMIT`; `make_service_limits` nas factories.
- **Complexidade:** Baixa.
- **Aceite:** RN-009 (contas atuais mantêm o limite), RN-008 (texto preservado).
- **Testes:** integração — em `test_migrations.py`: conta sem linha termina com 0,50, conta com 0,75 fica com 0,75, texto de interesses intacto, ida e volta; segunda linha em `service_limits` recusada; modelo e migração sem diferença.

#### T-003 — Limite global e da pessoa num lugar só
- **O que:** `domain/ai_limits.py`, `budget.py` (§6.1), troca em todos os pontos da §1.3, `AiBlocked` no lugar de `DailyLimitReached`, código `ai_paused` em `ErrorCode`, `just gen-client` e o caso novo em `messageFor` (texto provisório igual ao da §4.5). Os campos antigos da API continuam até a T-009.
- **Dependências:** T-002. **Complexidade:** Alta.
- **Aceite:** RF-010, RN-009 a RN-011; critério 6.
- **Testes:**
  - unit: `block` com cada combinação (só pessoa, só global, os dois, limite zero, global zero); porcentagem em 0, 39,9, 99,9 e 100;
  - integração: gasto de **outra** conta atinge o global e para enriquecimento, tradução, material e áudio; limite da pessoa para só a dela; aumentar o limite ou virar o dia ou o mês libera; mês de Brasília na virada em UTC; limite atingido entre a reserva e a segunda chamada devolve o termo à fila; conta suspensa é pulada;
  - api: prática, reprocessar, reprocessar falhas e áudio recusam com o código certo nos dois limites; revisar e capturar funcionam nos dois; versão sugerida fica pendente com o global atingido.

**Ajuste na implementação (sessão 1):** `AiBlocked` leva também o gasto e o limite da pessoa, porque `daily_limit_reached` continua devolvendo os dois campos até a T-009. Além do caso em `messageFor`, `useSubmitAttempt` ganhou o caso `ai_paused` (mensagem sem "Tentar de novo"), para que o limite zero não apareça como falha da avaliação antes da T-008. `daily_limit_reached` da lista de termos passa a valer para qualquer bloqueio.

#### T-004 — Suspensão
- **O que:** `application/accounts/suspend.py`, as quatro barreiras da §5.2, 403 no login.
- **Dependências:** T-002, T-003. **Complexidade:** Média.
- **Aceite:** RF-012, RN-012; critério 7.
- **Testes:** api — sessões de dois aparelhos caem na requisição seguinte; senha errada dá 401 e certa dá 403; reativada, entra e vê os mesmos dados. Integração — sessão criada depois da suspensão não vale; aparelhos de push apagados; `ReminderDispatcher` não avisa conta suspensa; reativar não envia aviso atrasado do dia.

#### T-005 — CLI de contas e limites
- **O que:** `cli/accounts.py` e `application/accounts/{limits,overview}.py`, comandos do PR 1 (§4.2).
- **Dependências:** T-003, T-004. **Complexidade:** Média.
- **Aceite:** RF-008, RF-010, RF-011, RF-012.
- **Testes:** integração — valores fora da faixa, com 3 casas e não numéricos recusados; limite de conta sem linha em `user_settings` cria a linha; gasto do dia e do mês por conta e total conferem com `provider_call_logs`; e-mail com maiúsculas e espaços; códigos de saída.

**Ajuste na implementação (sessão 2):** além de `limits.py` e `overview.py`, `application/accounts/` ganhou `lookup.py` (conta por e-mail) e `errors.py`. O limite global aceita de 0 a 999.999,99 (teto da coluna), com até 2 casas, como o da conta. Reativar uma conta já ativa não apaga as sessões dela. Reativar grava como "sem aviso" os horários de lembrete já vencidos no dia (`skip_due_slots`), para que um aparelho registrado antes do ciclo seguinte do worker não receba o aviso atrasado.

#### T-006 — Interesses e contrato do PR 1
- **O que:** `domain/interests.py`, `interests_for_prompt` nos dois processos (§6.2); campos novos de `/settings`, `/terms` e `/progress` (§4.1) **ao lado dos antigos**, para o frontend continuar compilando; `daily_cost_limit_usd` no `PUT` vira opcional e **é ignorado**; `just gen-client`; handlers do MSW.
- **Dependências:** T-003. **Complexidade:** Média.
- **Aceite:** RF-005, RF-009, RN-007, RN-008; critérios 4 e 5.
- **Testes:** unit — ordem, repetidos, código desconhecido, só temas, só texto, os dois, nenhum; prompt idêntico ao atual sem temas. Integração — temas chegam ao prompt do enriquecimento e ao da lacuna, nos dois idiomas; salvar não põe nada na fila. api — `PUT` com `daily_cost_limit_usd` não muda o limite; `ai_usage` nos três estados; `/progress` com o fuso da conta e Brasília sem fuso.
- **Ajuste na implementação:** `validate_settings` virou `validate_interests`, sem a validação do limite. O código `invalid_cost_limit` continua no contrato, sem uso pela API, até a T-009 tirar o campo da tela; até lá o campo de limite aparece, mas o valor é ignorado. `interest_topics` no `PUT` aceita no máximo 100 itens, só para limitar o corpo.

#### T-007 — Ofensiva e login suspenso
- **O que:** alinhamento e rodapé da Ofensiva; aviso de conta suspensa no `LoginForm` (§4.5).
- **Dependências:** T-004, T-006. **Complexidade:** Baixa.
- **Aceite:** ajuste da Ofensiva; critério 8.
- **Testes:** Vitest — rodapé com Amazonas, Brasília, `UTC−4` e sem nome; aviso de suspensão com 403 e o de sempre com 401.

#### T-008 — Avisos de limite
- **O que:** `limit-messages.ts` e os pontos da tabela "Avisos de limite": `TermList`, `useSubmitAttempt`/`AttemptForm` (o limite vira `Notice` amarelo; as outras falhas continuam vermelhas), `useReprocess`, reprocessar falhas, `RetryAudioButton`, `error-messages`.
- **Dependências:** T-006. **Complexidade:** Média.
- **Aceite:** RN-011.
- **Testes:** Vitest — cada célula da tabela; "Ver uso" só no limite da pessoa; na prática o texto digitado fica; nenhum "US$" nas mensagens.
- **Ajuste na implementação:** os textos dos limites ficam em `limit-messages.ts`, e o toast amarelo, em `features/ai-usage/toast-error.ts`, para não haver dependência circular com `error-messages.ts`.

#### T-009 — Configurações
- **O que:** `AiUsageCard`, `InterestPicker`, `SettingsForm` e `form-values` (sai `limit`, entram os temas, com a mesma lógica de alterações não salvas); token `--border-strong`. Por último, **remover os campos antigos da API** (§4.1), `cost-limit.ts` e o que sobrar sem uso, e rodar `just gen-client`.
- **Dependências:** T-006, T-008. **Complexidade:** Média.
- **Aceite:** RF-005, RF-008, RF-009; critério 5.
- **Testes:** Vitest — três estados do uso; barra vermelha só em 100%; marcar e desmarcar tema ativa e desativa "Alterações não salvas"; descartar; texto antigo preservado. api — a resposta não tem valores em dólar.
- **Ajuste na implementação:** o campo livre tem o rótulo "Algo mais?" e o exemplo do passo 3 também nas configurações, pois o `InterestPicker` é o mesmo. `formatUsd`/`formatUsdPrecise` saíram junto com `cost-limit.ts`; o código `invalid_cost_limit` saiu do contrato, e `AiBlocked` passou a levar só o bloqueio. O valor de `--border-strong` no tema escuro não vem dos quadros.

#### T-010 — Documentação do PR 1
- **O que:** `deploy/README.md` (comandos da CLI; "Pausar" passa a ser `set-account-limit <email> 0` ou `set-global-limit 0`, nas seções 7.4 e 9.6; corrigir as menções ao limite de US$ 0,50 e à tela de configurações); `docs/how-it-works.md` (limite por conta e global); overview e plano de entregas.
- **Dependências:** T-005. **Complexidade:** Baixa. **Testes:** nenhum.

#### T-011 — PR 1 em produção (operacional, do usuário)
**Antes do merge:** nada a criar na VPS. Backup manual por precaução (runbook, 6.3).

**Depois:**
1. `list-accounts`: as duas contas ativas, com o limite que tinham, e o global em US$ 20,00.
2. Configurações no celular: porcentagem no lugar dos dólares, texto de interesses preservado. Escolher um tema e capturar um termo.
3. `set-global-limit 0`: "IA em pausa", termo novo espera, revisão funciona. Voltar para 20 e ver o termo ficar pronto sozinho.
4. Ofensiva: cartões alinhados e "no horário do Amazonas".
5. Atualizar o `AGENTS.md`: linha do ADR 0024 na tabela de decisões (o workflow não altera esse arquivo).

> **Resultado (2026-12-28):** PR #56 mesclado e em produção (`14bf7ad`), sem o backup manual. `list-accounts` mostrou as contas com o limite que tinham e o global em US$ 20,00; `set-global-limit` foi a 0 e voltou a 20. No app, porcentagem de uso, temas salvos e Ofensiva conferidos; as frases de um termo novo usaram os temas escolhidos. `suspend-account` foi aplicado à conta de teste, sem conferir a queda de uma sessão aberta. A espera na fila e a retomada com a IA em pausa não foram repetidas em produção, por decisão do usuário; os avisos na tela foram conferidos no ambiente local.

### 7.4 Fase B — Cadastro (PR 2)

> **Depois deste blueprint, a [F-27](../reliability/blueprint-reliability.md) entrou na `main`.** Vale para as sessões 5 a 9:
> - As rotas públicas novas (`/invite/$token` e `/link-google`) usam `OpeningScreen` como `pendingComponent`, como o `/login`: sem isso, a tela fica em branco até o arquivo da rota chegar.
> - Nada novo entra nas listas do que vai ao Sentry. O token do convite, a senha, o e-mail e o `code` e o `state` do Google nunca vão (§3.4 da F-27).

#### T-012 — Migração `0018`, modelos e configuração
- **O que:** §2.2, §4.4; `public_base_url` em `Settings`; secret `google_client_secret` no serviço `api` e no bloco `secrets` do `compose.prod.yaml`; `.env.example`; factories de convite e de fluxo.
- **Complexidade:** Média.
- **Aceite:** base de RF-001, RF-019 a RF-021.
- **Testes:** integração — conta sem senha e sem Google recusada; `google_sub` repetido recusado; `used_accounts` acima do máximo recusado; contas atuais intactas na ida e volta; downgrade com conta só Google para com mensagem. unit — variáveis vazias, limite de tentativas inválido. `docker compose config` válido.
- **Ajuste na implementação:** com `password_hash` nulo possível, o login com senha de uma conta só Google já responde como e-mail inexistente (401 genérico, com o hash descartável).

#### T-013 — Convites
- **O que:** `domain/invites.py`, `application/accounts/invites.py`, comandos do PR 2, coluna do convite em `list-accounts`.
- **Dependências:** T-012. **Complexidade:** Média.
- **Aceite:** RF-001, RN-001, RN-003, RN-004.
- **Testes:** unit — situação em cada caso e no instante exato do vencimento. Integração — só o hash no banco; o link impresso é aceito por `check_invite`; padrões e valores mudados; cancelar não afeta contas criadas.
- **Ajuste na implementação:** tetos técnicos em `domain/invites.py` (36.500 dias e o máximo de um `INTEGER` em contas), para um valor absurdo dar mensagem em vez de erro do banco. `cancel-invite` só grava `cancelled_at` em convite válido; esgotado ou vencido mantém a situação e o comando avisa. A coluna do convite em `list-accounts` mostra a anotação ou, sem ela, o id.

#### T-014 — Criar a conta com o convite
- **O que:** §6.4: `signup.py`, `open_session.py`, `create_user` sobre a mesma base; regras de e-mail e senha em `domain/auth.py`.
- **Dependências:** T-012, T-013. **Complexidade:** Alta.
- **Aceite:** RF-003, RN-001, RN-002, RN-005, RN-009, RN-016; critérios 1 a 3.
- **Testes:** integração, com **sessões reais em paralelo** (modelo: `test_practice_concurrency.py`):
  - convite de 1 conta e 5 cadastros simultâneos: 1 conta; convite de 5 e 12 simultâneos: exatamente 5;
  - dois cadastros simultâneos com o mesmo e-mail: 1 conta e 1 uso;
  - e-mail repetido devolve o uso; cancelar durante o cadastro;
  - coreano B1 nasce com esse curso ativo e só ele, limite de 0,20, fuso válido gravado e inválido nulo;
  - `create-user` continua igual.
- **Ajuste na implementação:** `signup.py` já traz `check_signup_email` (passo 1) e `signup_with_password`, para as rotas da T-017 ficarem finas; o convite é conferido antes do hash da senha, que é caro numa rota pública. O e-mail passa a recusar espaço no meio e caractere de controle. `create-user` agora também grava a linha de `user_settings`, com os mesmos valores que já valiam sem ela.

#### T-015 — Provedor Google
- **O que:** port, adapter e fake (§6.6); `get_google_identity` no container (`None` sem credenciais).
- **Dependências:** T-001 (feita), T-012. **Complexidade:** Média.
- **Aceite:** RN-022.
- **Testes:** unit, com `httpx.MockTransport` — parâmetros da URL e PKCE; cada conferência do ID token falhando sozinha (emissor, audiência, vencido, nonce, e-mail não verificado, `sub` longo); 400, 500, tempo esgotado e resposta sem `id_token`; logs sem código, token, segredo ou e-mail.
- **Ajuste na implementação:** o adapter também recusa e-mail ausente ou malformado no ID token (`invalid_email`) e o devolve normalizado. Ele não escreve log: levanta `IdentityError` só com o código, sem encadear a exceção original, e quem registra é a T-016.

#### T-016 — Fluxo do Google e login
- **O que:** `domain/google_login.py`, `application/auth/google.py` (§5.4, §6.6), login de conta sem senha (§6.5).
- **Dependências:** T-014, T-015. **Complexidade:** Alta.
- **Aceite:** RF-019 a RF-021, RN-022, RN-023; critérios 9 e 10.
- **Testes:** integração, com o fake — cada linha da tabela "Entrar com o Google" do FRD; `state` errado, repetido e vencido; identidade vencida depois de 30 min; conflito com outro Google não altera a conta; mudar o e-mail no Google continua entrando; ligar com senha errada, certa e em conta suspensa; duas ligações simultâneas; linhas vencidas apagadas no `start`; conta só Google no login por senha dá 401.
- **Ajuste na implementação:** com o `state` errado ou repetido, a linha do fluxo e o cookie ficam, ao contrário do diagrama da §5.4: apagá-los derrubaria a aba mais nova, que é a que vale, ou uma identidade já confirmada. Vencido, erro do Google e troca recusada apagam a linha. O passo de `google/pending` é calculado na leitura, pela conta do e-mail: se ela surgir durante o cadastro, a resposta passa de `signup` para `link`. `return_to` também recusa caractere de controle, porque o navegador descarta tabulação e quebra de linha. O login e a ligação usam a mesma conferência de senha, `check_account_password`. Falhas ficam no log `google_login_failed`, só com o motivo; no conflito com outro Google sai também `google_identity_conflict`, só com o id da conta (§1.5).

#### T-017 — Rotas do PR 2
- **O que:** §4.1 (PR 2), cookies, limites de tentativas, redirecionamentos, `just gen-client`, handlers do MSW.
- **Dependências:** T-013, T-014, T-016. **Complexidade:** Média.
- **Aceite:** RF-002, RF-003, RF-019 a RF-021, RN-004, RN-020; critério 2.
- **Testes:** api — os quatro convites inválidos dão a mesma resposta; `check` e `email-check` não gastam; 429 em cada grupo e contador do login compartilhado com `google/link`; cada redirecionamento da §6.6; `return_to` malicioso ignorado; cookie com convite malformado não vai para o `Location`; atributos dos cookies; cookie do fluxo apagado no fim; POST sem `Origin` dá 403; `PUT /settings/interests` sem sessão dá 401 e só altera a própria conta; sem credenciais, `options` falso e `start` 503.
- **Ajuste na implementação:** o log de acesso do uvicorn grava o endereço inteiro, com o código do Google; um filtro em `core/logging.py` tira os parâmetros do retorno. Os cookies ficam em `api/cookies.py`. Com o convite do cookie malformado, os destinos `/invite/<token>` viram `/login?google=failed`. Idioma e nível fora da lista respondem o 422 padrão, sem código. A senha acima de 1.024 caracteres também.

#### T-018 — Moldura e login
- **O que:** `AuthFrame`, `PasswordField`, `GoogleButton`, `google-availability` com o resultado da T-001, login novo (§4.5, §6.7). Trocar o teste atual que proíbe "Google" no login; o de "Esqueci minha senha" fica.
- **Dependências:** T-001, T-017. **Complexidade:** Média.
- **Aceite:** RF-007, RF-019; critério 11.
- **Testes:** Vitest — botão no navegador, no app instalado (Android, computador, iPhone) e com `options` falso; os três avisos; `redirect` preservado na ida ao Google; botão reativado ao voltar pelo histórico.

#### T-019 — Ligar o Google
- **O que:** `/link-google` (§4.5).
- **Dependências:** T-018. **Complexidade:** Baixa.
- **Aceite:** RF-021; critério 9.
- **Testes:** Vitest — e-mail exibido; senha errada; suspensa vai ao login com o aviso; fluxo vencido vai ao login com o aviso de falha.

#### T-020 — Passo 3 e painéis "Saiba mais"
- **O que:** `/welcome` e o componente de painel com os dois conteúdos, em inglês e coreano (§4.5, §6.8).
- **Dependências:** T-009, T-017. **Complexidade:** Média.
- **Aceite:** RF-004; critérios 3 e 4.
- **Testes:** Vitest — "Pular" não chama a API; continuar grava e vai ao início; falha mantém a tela; exemplos no idioma ativo, com `lang` certo; painel fecha com "Entendi", Esc e toque fora, e devolve o foco; sem sessão, vai ao login.

> **Ajuste na implementação (sessão 8, T-018 a T-020):**
> - A moldura, o título com o passo, a senha, o botão e a divisória ficam em `features/auth/`; o passo 3 e os painéis, em `features/signup/`. O T-021 reaproveita `AuthFrame` (`variant="steps"`), `AuthTitle`, `PasswordField`, `GoogleButton` com `useGoogleStart({ inviteToken })` e `LearnMore topic="level"`.
> - O `beforeLoad` com sessão virou `requireUser`, usado por `_authenticated` e `/welcome`; o voltar do Android virou o hook `useCloseOnBack`, também usado pelo painel dos lembretes.
> - No toque fora, o Base UI não devolve o foco onde não há `focus({ preventScroll })` (caso do Chrome no Android): o `LearnMore` devolve ao fechar.
> - Casos que a §4.5 não descreve: `/link-google` com identidade de cadastro vai ao login com o aviso de falha; falha de rede ao abrir mostra `ErrorState`; 429 no botão do Google e na ligação mostra o aviso de muitas tentativas.
> - Achados baixos: `/welcome` abre com os interesses que a conta já tem, porque gravar substitui tudo, e "Pular" fica desativado durante a gravação.
> - Conferência com os quadros (2026-12-29, 360 e 1280 px): espaçamentos, cores e o destaque dos exemplos ajustados.

#### T-021 — Convite e passos 1 e 2
- **O que:** `/invite/$token` e `features/signup/` (§5.3, §6.8).
- **Dependências:** T-018, T-020. **Complexidade:** Alta.
- **Aceite:** RF-002, RF-003, RF-020, RN-002, RN-004, RN-005; critérios 1 a 3 e 10.
- **Testes:** Vitest — cada linha das tabelas da §6.8; os dois erros do passo 1 juntos; senha ausente do `sessionStorage`, da URL e da chamada do passo 1; voltar do passo 2 mantém o e-mail; recarregar em `?step=2` com e sem o Google; convite válido e inválido com sessão aberta; rede fora do ar; duplo toque em "Criar conta" envia uma vez; fuso enviado; painel do nível muda com o idioma.

> **Ajuste na implementação (sessão 9, T-021):**
> - A abertura confere o convite e a sessão numa consulta própria, sem observar `me`, para a sessão criada no cadastro não mostrar "Você já tem uma conta".
> - Depois de criar a conta, saem do cache só as consultas sem observador, e não o cache todo, para a tela atual não buscar de novo antes de sair.
> - 429 mostra o aviso de muitas tentativas. Falha da consulta do e-mail mostra "Não foi possível continuar".
> - Correção da revisão: `lib/monitoring.ts` só deixa sair `filename`/`abs_path` de arquivos do build (`/assets/`). Num erro sem pilha nem arquivo, o SDK usa o endereço da tela, que em `/invite/<token>` levaria o token ao Sentry.
> - Achados baixos: mudar o e-mail ou a senha exige conferir de novo antes do passo 2, e `invalid_email` ou `password_too_short` no `POST /signup` voltam ao passo 1 com o erro no campo.

> **Ajustes depois do teste local (2026-12-30), aprovados no protótipo `ContasMovimento`:**
> - O painel do nível diz que o vocabulário das frases fica mais avançado com o nível.
> - Os passos deslizam com View Transitions, só no painel do formulário. A regra é `signupTransition`, no `defaultViewTransition` do roteador; navegador sem suporte a tipos de transição e "reduzir movimento" trocam sem animar.
> - Depois de criar a conta, `/welcome` é carregada antes da troca e o `pendingMs` dela sobe, para a tela de abertura não piscar entre os passos 2 e 3.
> - Tela final em `/welcome?done=true` (`SignupDone`), com o confete do fim da sessão, agora em `lib/confetti.ts`.

#### T-022 — Documentação do PR 2
- **O que:** `deploy/README.md`: seção 12 "Contas e convites" (convidar, cancelar, suspender, console do Google, trocar o secret, desligar o botão), `google_client_secret` no layout e na seção 1.3, "Primeiro usuário" e nota de rollback (§9); README, how-it-works, overview, plano de entregas e quadro de telas.
- **Dependências:** T-017 a T-021. **Complexidade:** Baixa. **Aceite:** a T-023 pode ser seguida só pelo runbook. **Testes:** nenhum.

> **Ajuste na implementação (sessão 9, T-022):**
> - No runbook, "Contas e convites" é a seção 13: a 12 já é o monitoramento (F-27).
> - O risco "Rollback do PR 2" da §9 estava incompleto: o `migrate` da imagem anterior falha com `Can't locate revision` (conferido com o Alembic). O runbook (§4) manda reimplantar com `--no-deps`, sem o `migrate`.

#### T-023 — PR 2 em produção (operacional, do usuário)
**Antes do merge.** Sem o arquivo do secret, o `docker compose up` do deploy falha.

1. Na VPS, como root, com o secret do cliente **Nexo produção**:

```bash
read -rs SECRET && printf %s "$SECRET" > /opt/vocab/deploy/secrets/google_client_secret && unset SECRET
chown deploy:deploy /opt/vocab/deploy/secrets/google_client_secret
chmod 444 /opt/vocab/deploy/secrets/google_client_secret    # motivo na seção 1.3 do runbook
```

2. Em `/opt/vocab/.env`: `GOOGLE_CLIENT_ID=<client ID de produção>`, `GOOGLE_TIMEOUT_SECONDS=10` e `SIGNUP_RATE_LIMIT=20/minute`. **Não** pôr `GOOGLE_CLIENT_SECRET`, nem vazio: a variável tem precedência sobre o arquivo.
3. Conferir no console a URI de produção, letra por letra. Backup manual (runbook, 6.3).

**Depois do merge:**

4. Logs da `api` sem `google_login_disabled`.
5. `create-invite --note "teste"`: abrir numa janela anônima, criar a conta com senha, estudando coreano. Conferir idioma, nível e exemplos. Abrir o mesmo link de novo: convite inválido.
6. Outro convite, criar a conta com um Google sem conta no app.
7. Na sua conta: entrar com o Google, informar a senha uma vez, sair e entrar de novo direto.
8. Google sem conta e sem convite: aviso de beta.
9. App instalado no Android: o botão aparece ou não, conforme a T-001; se aparece, entra e continua no app.
10. Suspender as contas de teste (a exclusão chega na entrega B).
11. `AGENTS.md`: linha do ADR 0023, `adapters/identity/` e `/auth` por convite.

> **Resultado (2026-12-30):** PR #62 mesclado e em produção (`00fb56c`), na segunda tentativa: a primeira parou na conexão SSH, antes de mudar a VPS. Backup feito antes. O usuário conferiu: cadastro com senha pelo convite, sair e entrar de novo; convite usado recusado; Google ligado à conta que já existia, com a senha pedida uma vez; e login com o Google no app instalado no Android, que termina dentro do app. Conta de teste suspensa.
>
> **Não conferido em produção:** conta nova criada pelo Google e Google sem conta e sem convite. Ficam para o primeiro convite real.

**Nenhum convite real ainda:** o primeiro sai depois das entregas A e B, da F-23 e do convite a instalar o app ([I-20](../ideas.md#i-20--convidar-a-instalar-o-app)).

### 7.5 Grafo de dependências

```
T-001 ───────────────────────────────┬────────────► T-015, T-018
T-002 ─► T-003 ─┬─► T-004 ─► T-005 ─► T-010 ─┐
                └─► T-006 ─► T-007           ├─► T-011
                      └───► T-008 ─► T-009 ──┘
T-011 ─► T-012 ─┬─► T-013 ─► T-014 ─┐
                └─► T-015 ──────────┴─► T-016 ─► T-017 ─► T-018 ─► T-019
                                                   └────► T-020 ─► T-021 ─► T-022 ─► T-023
```

## 8. Matriz de Rastreabilidade

| Requisito | Tarefas |
|---|---|
| RF-001 | T-013 |
| RF-002 | T-017, T-021 |
| RF-003 | T-014, T-017, T-020, T-021 |
| RF-004 | T-006, T-020 |
| RF-005 | T-006, T-009 |
| RF-007 | T-018 |
| RF-008 | T-005, T-009 |
| RF-009 | T-006, T-009 |
| RF-010 | T-002, T-003, T-005 |
| RF-011 | T-005, T-013 |
| RF-012 | T-004, T-005 |
| Ajuste da Ofensiva | T-006, T-007 |
| RF-019 | T-015 a T-018 |
| RF-020 | T-016, T-017, T-021 |
| RF-021 | T-016, T-017, T-019 |
| RN-001, RN-003 | T-013, T-014 |
| RN-002 | T-013, T-014, T-017 |
| RN-004, RN-005 | T-013, T-014, T-017, T-021 |
| RN-007, RN-008 | T-002, T-006, T-009, T-020 |
| RN-009 | T-002, T-003, T-014 |
| RN-010 | T-002, T-003 |
| RN-011 | T-003, T-008, T-009 |
| RN-012 | T-004, T-007, T-016, T-018 |
| RN-016 | T-014, T-021 |
| RN-020 (login e cadastro) | T-012, T-017 |
| RN-022, RN-023 | T-015, T-016, T-019 |

Entregas B e C: RF-006, RF-013 a RF-018, RN-006, RN-013 a RN-015, RN-017 a RN-019, RN-021, RN-024.

| Critério de aceite | Tarefas |
|---|---|
| 1 | T-014, T-023 |
| 2 | T-013, T-017, T-021 |
| 3 | T-014, T-020, T-021 |
| 4 | T-002, T-006 |
| 5 | T-006, T-009 |
| 6 | T-003 |
| 7 | T-004 |
| 8 | T-007 |
| 9 | T-016, T-019 |
| 10 | T-016, T-021 |
| 11 | T-001, T-018, T-023 |

| Edge case do FRD | Tratamento |
|---|---|
| Duas pessoas no último uso | `UPDATE` condicional (§6.4, T-014) |
| Convite vence ou é cancelado no preenchimento | Conferido de novo na criação (T-014, T-021) |
| Convite aberto com sessão iniciada | §6.8 (T-021) |
| Fecha o app nos interesses | A conta já existe; abre no início (T-020) |
| Gasto em andamento ao atingir o limite | A chamada termina (§6.1) |
| Limite zero | `PAUSED` em todas as telas (T-003, T-008, T-009) |
| Cancela o Google ou o Google falha | Volta à tela de origem com aviso (T-016, T-018, T-021) |
| Google não volta para a PWA | T-001 decide; botão escondido (T-018) |

## 9. Riscos e Pontos de Atenção

- **Secret antes do merge do PR 2.** Sem o arquivo, o deploy falha (T-023).
- **App desatualizado logo após o PR 1.** Quem não aceitou "Nova versão disponível" verá valores vazios no cartão de uso, e salvar as configurações falhará até atualizar. O servidor ignora o limite enviado pelo app antigo.
- **Rollback do PR 1:** a imagem anterior roda no schema novo; as colunas novas são ignoradas e o limite global deixa de valer. Também exige reimplantar sem o `migrate` (runbook §4).
- **Rollback do PR 2:** a imagem anterior também roda (sem o `migrate`; ver a nota da T-022), mas uma conta só com Google não consegue entrar (erro no login por senha). Não rodar o downgrade havendo contas assim.
- **Cliente do Google sem uso por 6 meses é apagado** pelo Google, com aviso por e-mail 30 dias antes. Afeta sobretudo o de desenvolvimento.
- **Tela do Google mostra o domínio, não "Nexo"**, até a verificação da marca (entrega C). O botão aprovado usa a borda do app, e não a cinza da [diretriz](https://developers.google.com/identity/branding-guidelines): rever nessa verificação.
- **Código do Google no log de acesso da `api`:** a URL de retorno é registrada pelo uvicorn. O código vale uma vez, já foi trocado e não serve sem o segredo e o `code_verifier`.
- **Limite de tentativas em memória:** zera a cada deploy e vale por processo, como o do login. Serve para uma `api` só.
- **Convite na conversa errada:** quem tiver o link entra. Mitigação: 1 conta e 7 dias por padrão, e `cancel-invite`.
- **Coreano do painel do nível:** é o único texto novo sem quadro aprovado. As duas frases foram revisadas pelo Claude em 2026-12-29, a pedido do usuário (a usuária do coreano é iniciante), e ficam como estão: gramática e ortografia corretas, no estilo polido `-아/어요`. Não houve revisão de um falante nativo.
- **Custo da soma mensal:** com o índice novo, são alguns milhares de linhas por mês. Se crescer muito, guardar o total do mês.

## 10. Fora do Escopo Técnico

- Entregas B e C (§1.2). O vínculo de `provider_call_logs` com a conta, que hoje apaga em cascata, muda na B: até lá não há exclusão de contas.
- Tela de administração, pedido de convite, trocar e-mail, desligar o Google.
- Google One Tap e SDK do Google no navegador: o fluxo é todo no servidor.
- Aviso ao operador quando um limite é atingido (B); até lá, `list-accounts`.
