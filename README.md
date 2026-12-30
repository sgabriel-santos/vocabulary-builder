<p align="center">
  <img src="docs/redesign/assets/nexo-icon.svg" alt="Logo do Nexo: dois balões de fala, com as letras n e 넥" width="96">
</p>

<h1 align="center">Nexo</h1>

<p align="center">
  Anote a palavra uma vez; o app transforma em vocabulário ativo.<br>
  <a href="https://nexo.gbs-software.com.br/"><strong>nexo.gbs-software.com.br</strong></a>
</p>

O Nexo é um app para aprender vocabulário de **inglês** e **coreano**, feito para quem fala português. Você anota as palavras e expressões que encontra em vídeos, leituras e conversas, e ele cuida do resto: explica, dá exemplos, põe áudio e traz cada uma de volta na hora de revisar.

Funciona no navegador e pode ser instalado no celular (PWA). É um projeto pessoal em uso, e **o acesso não é aberto**: o cadastro é só por convite, gerado pelo operador, com senha ou com a conta do Google, na preparação de um beta fechado.

## O problema

Quem estuda um idioma anota muita palavra e revê pouca. A lista cresce, o contexto se perde e quase tudo é esquecido. O Nexo parte dessas anotações e faz o trabalho que costuma impedir o hábito: buscar significado, montar exemplos e decidir o que revisar hoje.

## Como se aprende com ele

1. **Anote com o contexto.** Guardar uma palavra leva segundos. A frase em que ela apareceu vai junto e ajuda a escolher o sentido certo.
2. **Entenda.** A IA traz sentidos, tradução, pronúncia escrita e exemplos no seu nível e com os seus interesses. Tudo ganha áudio.
3. **Revise na hora certa.** A repetição espaçada (algoritmo FSRS) estima quando você está perto de esquecer cada palavra e a traz de volta nesse momento. O que é difícil aparece mais; o que você já sabe, menos.
4. **Suba de dificuldade.** Os exercícios acompanham a memória: primeiro escolher a tradução, depois entender de ouvido, por fim escrever a palavra que falta na frase.
5. **Use.** Reconhecer uma palavra não é saber usá-la. Na prática, você escreve uma frase com termos sorteados, a IA corrige e sugere uma versão melhor, e você pode gravar a sua voz para comparar.
6. **Volte todo dia, por pouco tempo.** Meta diária, ofensiva de dias seguidos e lembretes no celular, só quando você ainda não estudou.

A IA prepara o material e dá retorno, mas não decide quando revisar: isso é do algoritmo e da nota que você dá.

## O que vem por aí

Em ordem aproximada: beta fechado com convites, histórias com as suas palavras, diário, vídeos do YouTube e prática de fala. Avaliação automática da pronúncia ainda não existe. Planos completos no [`delivery-plan.md`](docs/delivery-plan.md).

## Documentação

| Documento | Para quê |
|---|---|
| [`how-it-works.md`](docs/how-it-works.md) | Ver como cada parte funciona, com diagramas |
| [`project-overview.md`](docs/project-overview.md) | Visão, escopo, domínio e roadmap |
| [ADRs](docs/adr/README.md) | Decisões de arquitetura e seus motivos |
| [`deploy/README.md`](deploy/README.md) | Operação em produção |

---

# Desenvolvimento

Backend em FastAPI (Python 3.14) e PostgreSQL 18; frontend em React e Vite (Node 26). No repositório, nos pacotes e no banco, o projeto se chama **Vocabulary Builder**; Nexo é o nome do app, ainda provisório.

## Pré-requisitos

| Ferramenta | Versão | Instalação |
|---|---|---|
| Docker + Compose | recente | [docs.docker.com](https://docs.docker.com/engine/install/) |
| uv | ≥ 0.12 | [docs.astral.sh/uv](https://docs.astral.sh/uv/getting-started/installation/) (instala o Python 3.14 sozinho) |
| pnpm | standalone (≥ 12) | `curl -fsSL https://get.pnpm.io/install.sh \| sh -` (o Node 26 que o frontend usa é baixado pelo próprio pnpm; ver abaixo) |
| just | ≥ 1.40 | `uv tool install rust-just` |

> **Node 26:** o `frontend/package.json` fixa o Node em `devEngines.runtime`; o pnpm baixa essa versão e roda os scripts com ela, mesmo que o Node padrão do sistema seja outro. Para usar o Node 26 direto no shell, há o `frontend/.nvmrc` (`nvm use`). No Ubuntu/WSL, o binário do Node 26 precisa da `libatomic1` (`sudo apt-get install -y libatomic1`).

## Como rodar

```bash
just setup        # cria o .env a partir do .env.example, instala as dependências (backend e frontend) e os hooks de pre-commit
just db-up        # sobe o Postgres local (127.0.0.1:5432) e espera ficar saudável
just migrate      # aplica as migrações
just seed         # cria o usuário de desenvolvimento (dev@example.com / dev-password-123)
just dev          # Postgres + API (:8000) + frontend (:5173); Ctrl+C encerra tudo
```

Abra **http://localhost:5173** e entre com `dev@example.com` / `dev-password-123`. O Vite faz proxy de `/api` para a API, reproduzindo a mesma origem da produção.

Verificação rápida da API: `curl localhost:8000/api/v1/health` → `{"status":"ok","database":"ok"}`.

Login direto pela API (requests que alteram estado exigem o header `Origin`):

```bash
curl -i -c cookies.txt -H "Origin: http://localhost:8000" -H "Content-Type: application/json" \
  -d '{"email":"dev@example.com","password":"dev-password-123"}' localhost:8000/api/v1/auth/login
curl -b cookies.txt localhost:8000/api/v1/auth/me
```

Para testar o cadastro, gere um convite com `cd backend && uv run python -m app.cli create-invite` e abra o link sem sessão. O botão do Google só aparece com `GOOGLE_CLIENT_ID` e `GOOGLE_CLIENT_SECRET` do cliente de desenvolvimento no `.env` ([runbook, 13.2](deploy/README.md#132-console-do-google-uma-vez)).

> **Portas ocupadas?** Se outro projeto já usa a 5432 ou a 8000, ajuste `POSTGRES_PORT` e/ou `API_PORT` no seu `.env` (ex.: 5433 e 8001). O `compose.yaml`, a API, o `just dev-backend` e o proxy do Vite leem essas variáveis.

## Comandos úteis

| Comando | O que faz |
|---|---|
| `just --list` | Lista todas as receitas |
| `just db-up` / `just db-down` | Sobe / para o Postgres local (o volume é mantido) |
| `just migrate` | `alembic upgrade head` |
| `just migration "mensagem"` | Gera uma migração por autogenerate (revise à mão antes de commitar) |
| `just dev` | Postgres + API + frontend em paralelo |
| `just dev-backend` / `just dev-frontend` | Só a API (reload, porta `API_PORT`) / só o frontend (HMR, porta 5173) |
| `just build-frontend` | Build de produção do frontend (`frontend/dist`, com service worker e manifest da PWA) |
| `just gen-client` | Regenera `frontend/src/api/schema.d.ts` a partir do OpenAPI; rode sempre que mudar rotas ou schemas |
| `just seed` | Cria o usuário de desenvolvimento (idempotente; recusado em produção) |
| `just create-user <email>` | Cria um usuário (senha via prompt, mínimo de 8 caracteres) |
| `just lint` / `just typecheck` / `just test` | Backend + frontend (o `test` do backend precisa do Docker) |
| `just format` | Formata backend (ruff) e frontend (prettier) |
| `just lint-backend` / `just typecheck-backend` | Ruff (lint + formato) / mypy strict |
| `just lint-frontend` / `just typecheck-frontend` | ESLint + Prettier / `tsc` |
| `just test-backend` | Todos os testes do backend com cobertura (precisa do Docker) |
| `just test-frontend` | Vitest + Testing Library + MSW |
| `just test-unit` / `test-integration` / `test-api` | Testes por camada (`unit` roda sem Docker) |
| `just build` | Build do frontend e das imagens Docker `vocab-api:local` e `vocab-web:local` |
| `uvx pre-commit run --all-files` | Roda todos os hooks (ruff, ESLint, Prettier, gitleaks, checagens de arquivo) em todo o repositório |

## Qualidade, CI e produção

- **Pre-commit** (instalado pelo `just setup`): hooks rápidos a cada commit; configuração em [`.pre-commit-config.yaml`](.pre-commit-config.yaml).
- **CI** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)): em todo PR e push fora da `main`, roda as mesmas receitas `just lint-*`, `typecheck-*` e `test-*`, verifica se o client gerado está em dia com a API (`contract`) e procura segredos com gitleaks.
- **Produção**: imagens `api` ([`backend/Dockerfile`](backend/Dockerfile)) e `web` ([`frontend/Dockerfile`](frontend/Dockerfile), Caddy + SPA), orquestradas por [`deploy/compose.prod.yaml`](deploy/compose.prod.yaml) num VPS. Setup do servidor, deploy, rollback e operação: [`deploy/README.md`](deploy/README.md).

## Variáveis de ambiente

Todas estão documentadas em [`.env.example`](.env.example), agrupadas em aplicação, banco, sessão/autenticação, seed de desenvolvimento e produção. O `just` carrega o `.env` automaticamente; sem ele, a API usa defaults equivalentes aos de desenvolvimento. Em produção, segredos ficam em `/run/secrets` (ver [ADR 0010](docs/adr/0010-docker-images-and-compose-layout.md)).
