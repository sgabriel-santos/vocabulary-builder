# Blueprint Técnico — Estabilidade e monitoramento

> F-27. Sem FRD, por decisão do usuário em 2026-12-28: não há regra de negócio nova, e as telas estão nos mockups. As regras de comportamento ficam na §2. Decisão de arquitetura: [ADR 0025](../adr/0025-monitoring-sentry.md). Três PRs: `feat/F-27-reliability` (#59), `feat/F-27-connection-screens` (#60) e `fix/F-27-connection-errors` (T-012).

## 1. Contexto

### 1.1 Problema

Em 2026-12-28 o usuário relatou, várias vezes e também fora de deploys:

- botões de nota apagados depois de responder (computador, 0/17);
- alternativas apagadas sem resposta (celular, 1/37);
- tela em branco ao abrir (celular, 22:00).

### 1.2 O que a análise encontrou

| # | Achado | Situação |
|---|---|---|
| A1 | Nenhuma requisição do app tem limite de tempo. Os botões ficam desabilitados enquanto a mutação está pendente | **Confirmado no código.** Explica por que a tela trava, não por que a resposta demora |
| A2 | Ao abrir, `_authenticated.tsx` espera `/auth/me` sem desenhar nada, e qualquer falha leva ao login, não só o 401 | **Confirmado no código** |
| A3 | `/assets/<inexistente>` responde 200 com o `index.html` e `Cache-Control: immutable` de um ano. O navegador, ou o precache do service worker, pode guardar HTML no lugar de um JavaScript | **Confirmado em produção.** Pode deixar o app em branco depois de uma troca de versão; não sabemos se foi o que ocorreu |
| A4 | O uvicorn fecha conexões ociosas em 5 s; o Caddy as reaproveita por até 2 min | **Reproduzido:** um 502 em 700 tentativas perto dos 5 s, nenhum com o limite em 150 s. Causa erro rápido, não travada |
| A5 | A conexão do banco só volta ao pool depois de a resposta ser enviada | **Reproduzido** com arquivos de 20 MB; não com 40 e 200 KB. Os áudios têm até 30 KB; as gravações, até 2 MB |
| A6 | Sem limite de espera no banco: um bloqueio penduraria a requisição | Fragilidade; nenhum causador encontrado |
| A7 | O deploy das 22:00:27 deixou o app fora por até 15 s | Coincide com o print em branco |
| A8 | Conexões de fora não chegaram à VPS por cerca de 10 min em 2026-12-27; o Caddy do host também oferece HTTP/3 | Hipótese de rede, a confirmar com o monitoramento |

Descartado: o worker segurar o banco durante chamadas à IA (a transação fecha antes) e chamadas à IA bloquearem a API (são assíncronas, com timeout).

**A causa das demoras continua desconhecida.** As sessões 1 e 2 limitam o dano, as 3 e 4 medem, e a T-011 decide o passo seguinte com os dados.

### 1.3 Decisões técnicas

| # | Decisão | Motivo |
|---|---|---|
| D1 | O limite de tempo fica no `fetch` de `client.ts`, com exceções por rota | Um lugar só; cobre também a leitura do corpo da resposta |
| D2 | Nova tentativa automática só em leituras e em `reveal`/`hint` | Não gravam nada. Uma nota repetida poderia contar duas vezes; o servidor a recusa pela versão, mas o app não deve depender disso |
| D3 | Limites do banco só na `api`; worker, CLI e migrações ficam como estão | Operações em lote podem passar de 8 s |
| D4 | O banco desiste antes do app (8 s < 10 s) | O servidor registra o motivo, em vez de só o app ver um timeout |
| D5 | `DbSession` com `scope="function"` | A conexão volta ao pool antes do envio (A5) |
| D6 | Cada tentativa que falha é relatada, mesmo que a seguinte dê certo | A nova tentativa não pode esconder o problema |
| D7 | Tela de abertura também em HTML puro no `index.html` | Cobre o tempo de baixar o JavaScript, em que o React ainda não existe |
| D8 | Sem túnel para o Sentry | ADR 0025 |

## 2. Regras de comportamento

| # | Regra |
|---|---|
| R1 | Nenhuma ação deixa a tela presa: toda requisição termina em resposta ou erro dentro do limite da §3.1 |
| R2 | Só um 401 leva ao login |
| R3 | Ao estourar o limite na revisão, os botões voltam com a mensagem de erro que já existe, e a resposta dada continua na tela |
| R4 | Depois de 4 s de espera, a abertura e a conferência da resposta avisam que está demorando |
| R5 | Sem internet na abertura, o app tenta de novo sozinho quando a conexão volta |
| R6 | Nota que talvez tenha sido gravada (timeout) não é reenviada sozinha. Se o usuário tocar de novo e ela já existir, vale o fluxo atual de cartão desatualizado: aviso e sessão recarregada |
| R7 | Ao Sentry vão só os dados da §3.4. Na dúvida, o dado não vai |

## 3. Especificação

### 3.1 Limites de tempo e novas tentativas no app

| Rota | Limite por tentativa | Tentativas automáticas |
|---|---|---|
| Padrão, leituras | 10 s | até 2 novas (como hoje) |
| Padrão, escritas | 10 s | nenhuma |
| `GET /auth/me` (abertura) | 10 s | 1 nova |
| `POST /cards/{id}/exercise/reveal` e `/hint` | 10 s | 1 nova, após 1 s, só em erro de rede, timeout ou 5xx |
| `POST /terms/bulk` e sua prévia, `POST /terms/{id}/merge` | 30 s | nenhuma |
| `POST /practice/attempts` | 60 s | nenhuma |
| `PUT /practice/attempts/{id}/recording` | 60 s | nenhuma |
| Pré-carga de áudio (`prefetch.ts`) | 20 s | nenhuma |

O limite da prática fica acima do pior caso do servidor: duas avaliações de 15 s, 1 s de espera e 8 s de áudio, 39 s no total.

```ts
// api/request-timeout.ts
export class RequestTimeoutError extends Error {}
export function timeoutFor(method: string, pathname: string): number
export async function fetchWithTimeout(request: Request, ms = timeoutFor(...)): Promise<Response>
```

- O sinal é `AbortSignal.any([request.signal, AbortSignal.timeout(ms)])`. Só o estouro do limite vira `RequestTimeoutError`; cancelamento por quem chamou continua `AbortError`, sem relato e sem mensagem.
- O estouro durante a leitura do corpo também precisa virar `RequestTimeoutError`: o corpo é lido dentro do limite, antes de devolver a resposta.
- `useUploadRecording.ts` e `prefetch.ts` usam a mesma função.
- `isTransient` sai de `useExerciseActions.ts` para `client.ts`: tudo que não for `ApiError`, ou `ApiError` com 5xx.

### 3.2 Servidor

**Arquivos ausentes (A3), `frontend/Caddyfile`:** `/assets/*` deixa de cair no `index.html`. Arquivo inexistente responde 404 com `Cache-Control: no-store`; o `immutable` vale só para arquivo existente. As rotas da SPA continuam no `index.html`.

**Conexões ociosas (A4), `backend/Dockerfile`:** `--timeout-keep-alive 150`, acima dos 2 min do Caddy, com um comentário do motivo.

**Banco (A5, A6), `adapters/db/engine.py`:**

| Configuração | Valor | Vale para |
|---|---|---|
| `statement_timeout` | 8 s | `api` |
| `lock_timeout` | 5 s | `api` |
| `idle_in_transaction_session_timeout` | 60 s | `api`; acima dos 39 s da prática, cuja requisição mantém aberta a sessão usada na autenticação |
| `pool_timeout` | 5 s | `api` |
| `hide_parameters` | ligado | todos: a mensagem de erro do SQLAlchemy inclui os valores, que são frases e termos |

`build_engine(settings, *, request_limits: bool = False)`; só `main.py` passa `True`. Os valores são constantes, não variáveis de ambiente.

`get_db_session` passa a ser usada com `Depends(..., scope="function")`. Nenhuma rota pode usar a sessão depois de devolver a resposta.

### 3.3 Sentry

| Parte | Módulo | Conteúdo |
|---|---|---|
| Backend | `core/monitoring.py` | `configure_monitoring(settings, *, service: Literal["api", "worker"])`, chamada em `create_app` e em `workers/__main__.py`; sem DSN, não faz nada |
| Frontend | `src/lib/monitoring.ts` | Único arquivo que importa `@sentry/react` |

Versões estáveis em 2026-12-28: `@sentry/react` e `@sentry/bundler-plugins` 11.29.0, `sentry-sdk` 3.1.0. A linha 3.x do Python e a 11.x do JavaScript renomearam opções; **confira os nomes na documentação da versão instalada** antes de usar. O que vale como critério são os testes da §3.4.

**Backend**
- Erros não tratados e respostas 5xx; tempo de todas as requisições, menos `/api/v1/health`; consultas SQL sem valores.
- `worker`: só erros e logs, sem medir as voltas do laço.
- Integração com o SDK do Gemini desligada: por padrão, ela envia prompts e respostas.
- O structlog não passa pelo `logging` padrão. Um processador próprio envia cada log a partir de `INFO`, com os campos permitidos, e transforma `logger.exception` em erro.
- `resolve_session` não muda: o id da conta é definido em `current_user`, em `api/deps.py`.

**Frontend**
- Erros não tratados, inclusive os do React; navegação e requisições, com cabeçalhos de rastreio só para `/api/`. Amostra de 100%: são poucos usuários.
- Guarda offline ligada, com até 30 eventos.
- Registro de cliques, console e interações **desligado**: o texto dos botões contém termos (ex.: `aria-label="Ouvir reliable"`).
- `setMonitoringUser(id | null)` ao carregar `/auth/me` e ao sair.
- `reportRequestFailure`, chamada pelo `fetchWithTimeout` a cada tentativa que falha:

| Campo | Valor |
|---|---|
| `kind` | `timeout`, `network` ou `http_5xx` |
| `method`, `route` | Rota com os ids trocados por `{id}`, sem query string |
| `waited_ms` | Tempo até falhar |
| `since_visible_ms` | Tempo desde que o app voltou à tela: mostra se a falha vem de conexão morta ao voltar do segundo plano |
| `connection` | `navigator.connection?.effectiveType`, quando existir |

Agrupado por `kind`, `method` e `route`. No máximo um evento por grupo por minuto. Com `navigator.onLine` falso, nada é relatado.

**Configuração**

| Variável | Onde | Observação |
|---|---|---|
| `SENTRY_DSN` | `.env` da VPS, `Settings` | Vazio desliga |
| `SENTRY_RELEASE` | `compose.prod.yaml`, de `IMAGE_TAG`, em `api` e `worker` | |
| `VITE_SENTRY_DSN`, `VITE_RELEASE` | Argumentos de build da imagem `web`: `vars.SENTRY_DSN_WEB` e o SHA | O DSN é público por natureza: vai no JavaScript. Não é segredo |
| `SENTRY_ORG`, `SENTRY_PROJECT` | Variáveis do GitHub | |
| `SENTRY_AUTH_TOKEN` | Secret do GitHub, montado com `RUN --mount=type=secret` | Nunca em `ARG` nem `ENV`. Só envia os source maps, apagados da imagem depois. Sem o token, o build funciona e não envia nada |

### 3.4 Dados permitidos

| Vai | Nunca vai |
|---|---|
| Id interno da conta | E-mail, nome, IP |
| Rota, método, status, tempo | Query string (a busca de termos e o `redirect` do login ficam nela), corpo, cookies, cabeçalhos |
| Tipo do erro e pilha de chamadas; nome do arquivo do app que não carregou | Valores de variáveis locais e parâmetros SQL |
| Campos de log permitidos: `event`, `level`, `request_id`, `method`, `path`, `status`, `duration_ms`, `server_ms`, `latency_ms`, `error_code`, `error_type`, `kind`, `outcome`, `reason`, `attempts`, `service`, `model` | Demais campos, inclusive `error_message`, `error`, `key` e `stack` |
| Versão do app, navegador e sistema | Termos, frases, prompts, respostas da IA, gravações, tela |

- **Mensagens de erro:** de `ValidationError` do Pydantic e de erros do SQLAlchemy sai só o tipo, porque a mensagem repete o conteúdo recebido.
- **Testes obrigatórios, nos dois lados:** com um transporte falso, provocar erros, requisições e logs que contenham marcadores (e-mail, termo, frase, cookie, busca) e procurar cada marcador no **envelope inteiro serializado**. Nenhum pode aparecer.

### 3.5 Telas (PR 2)

Mockups aprovados em 2026-12-28, canvas "Mockups do Nexo", faixa "Conexão lenta ou sem resposta".

| Situação | Quadro | Comportamento |
|---|---|---|
| Abrindo | `ConexaoAbrindoA`, `DesktopConexaoAbrindo` | Logo, "nexo" e três pontos, fundo claro. Igual no `index.html` e no `pendingComponent`, para não piscar na troca |
| Demorando (4 s) | `ConexaoDemorando` | "Está demorando mais que o normal. Ainda tentando…". O espaço do texto já fica reservado |
| Sem internet | `ConexaoSemInternet`, `DesktopConexaoSemInternet` | `navigator.onLine` falso. "Tentar de novo" e nova tentativa no evento `online` (R5) |
| Sem resposta | `ConexaoSemResposta`, `DesktopConexaoSemResposta` | Timeout, falha de rede, 5xx ou JavaScript que não carregou |
| Conferindo a resposta | `ConexaoRevisaoConferindo` | Opção tocada marcada, com indicador; as outras esmaecidas |
| Resposta demorando (4 s) | `ConexaoRevisaoDemorando` | O mesmo aviso, abaixo das opções, com `role="status"` |
| Salvando a nota | `ConexaoRevisaoSalvando` | Indicador no lugar do texto do botão tocado, sem mudar a largura |

- O quadro `ConexaoAbrindoB` (violeta) foi descartado: o Android já abre o app com fundo claro.
- O indicador da revisão só aparece depois de 300 ms, para não piscar em respostas rápidas. A marcação da opção tocada é imediata.
- No desktop, os estados da revisão são os mesmos, no layout que já existe.
- Escuta, lacuna e reconhecimento mostram o aviso de 4 s no mesmo lugar da mensagem de erro.
- Com "reduzir movimento", pontos e indicador ficam parados.

**JavaScript que não carregou:** no evento `vite:preloadError`, recarregar a página uma vez. A marca em `sessionStorage` impede repetição; se falhar de novo, mostrar "O Nexo não respondeu". Não recarregar em `/review` com uma resposta aberta nem com alteração não salva nas configurações: nesses casos, mostrar a tela de erro.

## 4. Tarefas

### 4.1 Sessões

| Sessão | Tarefas | Entrega | Leitura inicial | Modo |
|---|---|---|---|---|
| 1 | T-001, T-002 | Servidor: arquivos ausentes, conexões e limites do banco | §1.2, §1.3, §3.2; `frontend/Caddyfile`, `backend/Dockerfile`, `adapters/db/engine.py`, `core/container.py`, `api/deps.py`, `main.py` | autônoma |
| 2 | T-003 | Limites de tempo e novas tentativas no app | §2, §3.1; `api/{client,query-client}.ts`, `useExerciseActions.ts`, `useReviewSession.ts`, `useUploadRecording.ts`, `prefetch.ts` | autônoma |
| 3 | T-004 | Sentry na API e no worker | §3.3, §3.4, ADR 0025; `core/{config,logging,middleware}.py`, `main.py`, `workers/__main__.py`, `api/deps.py` | autônoma |
| 4 | T-005, T-006 | Sentry no app, build, deploy e documentação | §3.3, §3.4, ADR 0025; `main.tsx`, `router.ts`, `api/request-timeout.ts`, `vite.config.ts`, `frontend/Dockerfile`, `deploy.yml`, `compose.prod.yaml` | autônoma |
| — | T-007 | PR 1: Sentry configurado, deploy e validação | T-007 | operacional |
| 5 | T-008 | Telas de abertura | §2, §3.5; `index.html`, `main.tsx`, `router.ts`, `routes/{__root,_authenticated}.tsx`, `route-errors.test.tsx`, `BalloonArt.tsx`, `Logo.tsx` | autônoma |
| 6 | T-009 | Estados de espera na revisão | §2, §3.5; `ReviewSession.tsx`, `useReviewSession.ts`, `GradeButtons.tsx`, `exercises/` | autônoma |
| — | T-010, T-011 | PR 2, validação e análise dos dados | T-010, T-011 | operacional |
| 7 | T-012 | Avisos de falha na revisão e no início (PR 3) | §2, T-009, T-012; `features/review/{ReviewSession,ActionBand,GradeButtons,FocusFrame}.tsx`, `useReviewSession.ts`, `exercises/`, `features/home/HomeScreen.tsx`, `BalloonArt.tsx` | manual |

```
/blueprint-sessions docs/reliability/blueprint-reliability.md 1 2 3 4 --fix-medium
/blueprint-sessions docs/reliability/blueprint-reliability.md 5 6 --fix-medium
```

**Encerramento de toda sessão:** `just lint`, `just typecheck` e `just test` verdes; na 2, 4, 5 e 6, também `just build-frontend`.

### 4.2 PR 1 — Limites e monitoramento

#### T-001 — Arquivos ausentes e conexões ociosas

- **O que:** §3.2, Caddyfile e Dockerfile.
- **Complexidade:** Baixa.
- **Aceite:** com a imagem `web` local, `/assets/x.js` inexistente dá 404 com `no-store`; um arquivo real dá 200 com `immutable`; `/`, `/review` e `/terms/<id>` dão o `index.html` com `no-cache`; `/api/*` continua indo para a API. Conferir com `curl` e registrar no resumo da sessão.

#### T-002 — Limites do banco

- **O que:** §3.2, banco; `scope="function"` na sessão.
- **Complexidade:** Média.
- **Aceite:** R1 no servidor; D3 a D5.
- **Testes:** integração — com os limites, `pg_sleep` acima do limite e linha travada por outra conexão falham no prazo (valores curtos no teste); sem eles, nada muda; mensagem de erro sem os parâmetros. Api — com o pool reduzido a uma conexão e um cliente que não lê a resposta, outra requisição é atendida; a suíte inteira continua verde com o novo escopo.

#### T-003 — Limites de tempo no app

- **O que:** §3.1.
- **Complexidade:** Média.
- **Aceite:** R1, R3, R6.
- **Testes:** `timeoutFor` para cada linha da tabela; estouro antes da resposta e durante o corpo; cancelamento por quem chamou continua `AbortError`; `reveal` repete uma vez em timeout e em 502, e nunca em 4xx; nota **não** é repetida; na revisão, depois do estouro, os botões voltam com a mensagem e a resposta continua aberta; nota já gravada e tocada de novo segue o fluxo de cartão desatualizado.

#### T-004 — Sentry na API e no worker

- **O que:** §3.3 (backend) e §3.4; `sentry_dsn` e `sentry_release` em `Settings`; `.env.example`.
- **Complexidade:** Alta, pela privacidade.
- **Aceite:** R7; sem DSN, o SDK não é iniciado; `worker` e `api` distinguíveis no painel.
- **Testes:** os da §3.4, cobrindo erro em rota, erro do SQLAlchemy, `ValidationError`, `logger.exception`, log com campo fora da lista e chamada ao Gemini simulada; `/health` sem medição; a falha do envio não derruba a requisição.
- **Notas de implementação (2026-12-28):**
  - A mensagem é retirada de **todas** as exceções, não só das do Pydantic e do SQLAlchemy (§3.4): qualquer uma pode repetir o que o usuário enviou, e a R7 manda não enviar na dúvida. Vão o tipo e a pilha.
  - As integrações são listadas uma a uma (`default_integrations` e `auto_enabling_integrations` desligados), e evento, log e span são reconstruídos a partir de listas do que é permitido.
  - Uma resposta 5xx sem exceção não tratada (ex.: avaliação indisponível) vira o evento `server_error_response`, enviado pelo middleware de acesso.
  - O log de acesso do `/api/v1/health` também não é enviado, para não gastar a cota com o healthcheck.

#### T-005 — Sentry no app

- **O que:** §3.3 (frontend) e §3.4; `reportRequestFailure` ligada ao `fetchWithTimeout`; build com source maps no `Dockerfile` e no `deploy.yml`; `SENTRY_RELEASE` no compose.
- **Dependências:** T-003. **Complexidade:** Alta.
- **Aceite:** R7, D6; build sem token funciona; nenhum `.map` em `/srv`; o token não aparece em `docker history`; aumento do JavaScript inicial (gzip) medido e registrado no resumo.
- **Testes:** os da §3.4; um evento por grupo por minuto; offline não relata; cancelamento não relata; tentativa que falha e depois dá certo é relatada; ids trocados na rota; conta definida ao entrar e limpa ao sair.

- **Notas de implementação (2026-12-28):**
  - Como no servidor, a mensagem de todas as exceções é retirada, e evento e span são reconstruídos a partir de listas do que é permitido. As integrações são listadas uma a uma.
  - Ficam desligados os spans de recursos da página, tarefas longas, métricas da página (LCP, CLS, INP) e tempos por fase da requisição: os nomes saem de elementos da tela e de endereços, e a espera pelos tempos atrasava o fim do span. Logs do app não são enviados.
  - Nomes de tela só saem se forem uma rota conhecida; o resto vira `unmatched`.
  - Os source maps só são gerados quando há `SENTRY_AUTH_TOKEN`. As variáveis e o secret do GitHub são do **repositório**, porque o job de build não usa o Environment `production`.
  - JavaScript inicial (gzip): de 123,4 kB para 181,6 kB (+58,2 kB).

#### T-006 — Documentação

- `docs/project-overview.md`: F-27 e a linha de observabilidade; `docs/delivery-plan.md`: item da F-27 antes do PR 2 da F-22; `docs/scaffolding-specification.md`: `core/monitoring.py`.
- `deploy/README.md`: criar o projeto no Sentry, variáveis, como ler um erro e como desligar.
- `docs/accounts/privacy-policy.md`: linha do Sentry em "Quem recebe dados" e ajuste da frase que diz não haver ferramentas de rastreamento.
- `docs/redesign/mockups.md`: decisão das telas de conexão.
- **Fora da execução autônoma:** linha do ADR 0025 no `AGENTS.md`.

#### T-007 — Produção (operacional, do usuário)

1. Criar a organização no Sentry com dados na **União Europeia** (não dá para trocar depois) e dois projetos: `nexo-api` (FastAPI) e `nexo-web` (React).
2. No GitHub: variáveis `SENTRY_DSN_WEB`, `SENTRY_ORG` e `SENTRY_PROJECT`; secret `SENTRY_AUTH_TOKEN`. Na VPS: `SENTRY_DSN` no `.env`.
3. Merge num horário sem ninguém usando o app.
4. No Sentry: alerta por e-mail para erro novo e monitor de disponibilidade em `/api/v1/health`.
5. Validar: provocar um erro e ver o e-mail chegar; usar o app no celular e ver a requisição ligada à consulta no banco; conferir num evento real que não há termo, frase, e-mail nem IP.

### 4.3 PR 2 — Telas

#### T-008 — Abertura

- **O que:** §3.5, abertura e `vite:preloadError`; `_authenticated.tsx` só redireciona em 401.
- **Dependências:** T-003, mockups. **Complexidade:** Média.
- **Aceite:** R2, R4, R5; igual aos quadros em 360 px e no desktop.
- **Testes:** 401 leva ao login; 500, timeout e falha de rede mostram "O Nexo não respondeu" sem trocar a URL; sem internet mostra a tela própria e o evento `online` abre o app; aviso aos 4 s; "Tentar de novo" funciona; `preloadError` recarrega uma vez só e não recarrega nos dois casos protegidos; os testes de `route-errors.test.tsx` continuam valendo.

**Notas da implementação (sessão 5):**

- O aviso de 4 s também existe na tela estática do `index.html` (só CSS), para o caso de o JavaScript demorar. Na primeira tela, o tempo conta desde a navegação.
- O tratamento do `vite:preloadError` sempre cancela o evento: sem isso, o `lazyRouteComponent` do TanStack Router recarrega por conta própria e ignora os dois casos protegidos. Depois de uma falha assim, "Tentar de novo" recarrega a página.
- O erro fica em `_authenticated` e na raiz; por isso um erro de renderização de uma tela também mostra "O Nexo não respondeu".
- Limite conhecido: se o próprio JavaScript de entrada não carregar, não há `vite:preloadError` e a tela estática fica, com o aviso de demora.
- `/login` também usa a abertura como `pendingComponent`: aberto direto, ficava em branco até o arquivo da rota chegar (correção da revisão; na raiz não resolve).
- Cada arquivo que não carrega vira o evento `chunk_failed` no Sentry, só com o nome do arquivo (`/assets/...`), que é gerado no build e não contém dado do usuário. O `TypeError` que o router levanta em seguida continua chegando, ao lado dele.
- O CSS da fonte coreana (`fonts-ko`) é opcional: se falhar, é relatado, mas não recarrega a página.

#### T-009 — Espera na revisão

- **O que:** §3.5, revisão.
- **Dependências:** T-003, mockups. **Complexidade:** Média.
- **Aceite:** R3, R4; igual aos quadros.
- **Testes:** a opção tocada fica marcada na hora; indicador só depois de 300 ms; aviso aos 4 s e removido ao responder; indicador só no botão da nota tocada, também pelo teclado; leitor de tela recebe "Salvando a nota"; os sons e as animações atuais não mudam.

**Notas da implementação (sessão 6):**

- O aviso de 4 s vale para toda requisição da conferência, inclusive a dica e a troca para reconhecimento. Na múltipla escolha fica logo abaixo das opções, acima de "Trocar para reconhecimento"; nos demais, no lugar da mensagem de erro.
- O botão da nota tocada deixa de ficar esmaecido na hora; o indicador, o nome "Salvando a nota <nota>" e o anúncio ao leitor de tela entram juntos, depois de 300 ms.
- Ao trocar para reconhecimento depois de uma falha na conferência, a opção tocada antes deixa de contar como escolhida, para não aparecer como em conferência.
- Se a conferência falhar, a opção tocada continua marcada, sem o indicador (R3); os botões voltam a funcionar.

#### T-010 — Validação (operacional)

Depois do deploy, no Android: abrir em modo avião e religar a rede; abrir com rede lenta; revisar com a rede caindo no meio; comparar as telas com os mockups.

**Resultados (2026-12-29, produção, Android do usuário):**

| Cenário | Resultado |
|---|---|
| Abrir em modo avião | Ok, igual ao mockup |
| Modo avião já no início | O app continua de pé, mas mostra o mesmo erro duas vezes: T-012 |
| Modo avião na revisão | Cartão e opção marcada mantidos; o erro em texto vermelho destoa das outras telas: T-012 |
| Reabrir sozinho ao religar a rede | Ok |
| Abrir com rede lenta | Não testado |

Abrir sem internet gerou um `TypeError` no Sentry: o erro da requisição chegava à tela de erro e era enviado como erro de tela. Corrigido na T-012.

**Depois do PR 3 (#61, `21889e1`, em produção em 2026-12-29):** o usuário testou os avisos na múltipla escolha, sem relatar problema. A lacuna com o teclado aberto não apareceu na sessão de teste; no QA da T-012, o teclado foi só simulado. Sobre a nota não salva e o aviso do início não houve relato; foram conferidos nesse QA, com a API simulada. **Encerrada por decisão do usuário:** o que falta será conferido no uso normal do app.

#### T-011 — Análise dos dados (cerca de uma semana depois do PR 1)

Ler os grupos `timeout`, `network` e `http_5xx` e decidir:

| O que os dados mostrarem | Próximo passo |
|---|---|
| App esperou, e a API não recebeu a requisição | Rede. Testar o Caddy do host sem HTTP/3, combinando antes: afeta os outros sites da VPS. Se continuar, falar com a Hostinger |
| Falhas concentradas logo após voltar ao app (`since_visible_ms` baixo) | Conexão morta no retorno do segundo plano: limite menor na primeira requisição depois de voltar |
| API recebeu e demorou | Consulta ou bloqueio apontado no rastreio |
| Falhas só nos minutos de deploy | Deploy sem interrupção (rever o ADR 0011) |
| Nenhuma falha em uma semana | Encerrar a F-27 e manter os alertas |

**Primeiro caso (2026-12-29, 22:21 UTC, evento `dd1b7fb24077492e9a52e350731a056b`):** `timeout` em `POST /cards/{id}/exercise/reveal`. A primeira tentativa esperou 10 s e não tem registro na API; a segunda levou 1,37 s, com 15 ms na API. Aponta para a primeira linha da tabela, mas é um caso só, e o `since_visible_ms` não foi visto.

### 4.4 PR 3 — Avisos de falha

#### T-012 — Avisos de falha na revisão e no início

- **O que:** trocar as mensagens de erro em vermelho por um aviso no estilo das telas de abertura.
- **Dependências:** T-008, T-009, mockups aprovados em 2026-12-29. **Complexidade:** Média.
- **Correção incluída:** `ignoreRequestError`, em `lib/monitoring.ts` e `api/request-timeout.ts`, com teste. A falha de uma requisição não é mais enviada também como erro de tela.

**Quadros** (canvas "Mockups do Nexo", faixa "Conexão lenta ou sem resposta"):

| Situação | Quadro | Título | Texto |
|---|---|---|---|
| Múltipla escolha, sem internet | `ConexaoRevisaoSemInternet`, `DesktopConexaoRevisao` | Você está sem internet | Sua resposta continua marcada. Quando a conexão voltar, tente de novo. |
| Múltipla escolha, sem resposta | `ConexaoRevisaoSemResposta` | O Nexo não respondeu | Sua resposta continua marcada. Espere alguns segundos e tente de novo. |
| Lacuna, sem internet | `ConexaoRevisaoLacuna` | Você está sem internet | O que você escreveu continua aqui. Quando a conexão voltar, tente de novo. |
| Nota não salva, sem internet | `ConexaoRevisaoNota`, `DesktopConexaoNota` | Sua nota não foi salva | Você está sem internet. Quando a conexão voltar, toque na nota de novo. |
| Início, sem internet | `ConexaoInicio`, `DesktopConexaoInicio` | Você está sem internet | Parte das informações não carregou. Quando a conexão voltar, elas aparecem sozinhas. |

Textos sem quadro próprio, derivados dos aprovados (conferir com o usuário):

- **Sem resposta, nos demais casos:** título "O Nexo não respondeu" (na nota, "Sua nota não foi salva", com "O Nexo não respondeu." no início do texto) e "Espere alguns segundos e …" no lugar de "Quando a conexão voltar, …". No início: "Parte das informações não carregou. Espere alguns segundos e tente de novo."
- **Escuta e troca para reconhecimento:** não há resposta marcada; o texto começa com "Seu cartão continua aqui."

**Comportamento na revisão**

- O aviso inteiro fica na faixa de baixo (`ActionBand`), com `role="alert"`, e não no conteúdo: ao dar a nota, o verso pode ser longo e o esconderia. É uma exceção à altura fixa da faixa (RF-011 da repaginação).
- A faixa cresce sem cobrir o fim do conteúdo (a folga do `FocusFrame` acompanha) nem o campo da lacuna com o teclado aberto.
- Sem internet ou sem resposta é decidido por `navigator.onLine` no momento da falha. Qualquer erro que não recarregue a sessão (`card_stale`, `exercise_stale`, `card_not_found`) usa o aviso.
- Múltipla escolha e escuta: "Tentar de novo" repete a ação que falhou, inclusive a troca para reconhecimento. Na múltipla escolha, tocar em outra opção também vale como nova tentativa.
- Lacuna: se o envio falhar, "Enviar" vira "Tentar de novo" e envia o que está escrito no momento. Se a dica ou a troca falhar, "Enviar" não muda; toca-se de novo na dica ou na troca.
- Nota: não há "Tentar de novo"; toca-se na nota outra vez. A nota nunca é repetida sozinha (§3.1).
- O aviso sai quando uma nova tentativa começa; o aviso de 4 s continua como está (T-009).
- No desktop, "Tentar de novo" fica ao lado do texto, e os atalhos de teclado atuais continuam valendo.

**Comportamento no início**

- Um aviso só para as três consultas (progresso, contagem e sessão), no lugar do cartão da ofensiva quando o progresso falhar. "Tentar de novo" refaz só as que falharam.
- O que já carregou continua na tela, inclusive a meta e "Revisar". Bloco que falhou não aparece.
- Ao voltar a rede, as consultas com erro são refeitas sozinhas (`refetchOnReconnect`, já ligado).

- **Aceite:** R3, R4; igual aos quadros em 360 px e no desktop, com captura lado a lado; não sobra texto vermelho de falha de conexão nessas telas.
- **Testes:** cada linha da tabela de quadros; sem internet × sem resposta; "Tentar de novo" repete a mesma ação, também na escuta e na troca; a lacuna mantém e reenvia o texto; dica que falha não muda o "Enviar"; nota que falha é salva ao tocar de novo, sem repetição automática; o aviso sai na nova tentativa; início com uma, duas e três consultas com falha mostra um aviso só; a rede volta e os blocos aparecem.
- **Fora da tarefa:** as demais telas, que continuam com o `ErrorState`.

**Notas da implementação (sessão 7):**

- Lacuna no desktop: o aviso fica em cima e os dois botões embaixo, como na nota; ao lado do texto não cabem.
- "Seu cartão continua aqui." também vale na lacuna ainda vazia e quando a troca falha na múltipla escolha, em que a opção é desmarcada (T-009).
- Escuta: se a troca falhar, "Tentar de novo" repete a troca e ocupa o lugar de "Mostrar resposta"; o atalho Espaço ainda mostra a resposta.
- Início: se o progresso carregar, o aviso fica no lugar do bloco que faltou (meta ou vocabulário). Ao tentar de novo, volta o esqueleto. Uma falha ao atualizar dados que já estão na tela não gera aviso.
- Os avisos passageiros (desfazer, suspender) sobem junto com a faixa, para não cobrir o aviso de falha.

## 5. Fora do escopo

Deploy sem interrupção, mudanças no Caddy do host, uso sem internet, painel de custo da IA ([I-16](../ideas.md#i-16--monitoramento-de-uso-e-custo)) e as mudanças do workflow registradas em `.claude/workflows/README.md`.
