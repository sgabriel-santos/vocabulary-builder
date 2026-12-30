# Ponto de entrada único de comandos do projeto. `just --list` mostra todas as receitas.

set dotenv-load
set shell := ["bash", "-euo", "pipefail", "-c"]

# Lista as receitas
default:
    @just --list

# Instala dependências, hooks de pre-commit e cria o .env a partir do .env.example
setup:
    [ -f .env ] || cp .env.example .env
    cd backend && uv sync
    pnpm --dir frontend install
    uvx pre-commit install --install-hooks

# Sobe o Postgres local e espera ficar saudável
db-up:
    docker compose up -d --wait db

# Para os containers do ambiente local (mantém o volume)
db-down:
    docker compose down

# Postgres + API + worker + frontend em paralelo (Ctrl+C encerra tudo)
dev: db-up
    trap 'kill 0' EXIT; just dev-backend & just dev-worker & just dev-frontend & wait

# API com reload (porta API_PORT, padrão 8000)
dev-backend:
    cd backend && uv run uvicorn app.main:create_app --factory --reload --port ${API_PORT:-8000}

# Worker de enriquecimento e áudio (sem reload; reinicie após mudar o código)
dev-worker:
    cd backend && uv run python -m app.workers

# Frontend com HMR em :5173 (proxy de /api para a API_PORT)
dev-frontend:
    pnpm --dir frontend dev

# Build de produção do frontend (gera frontend/dist)
build-frontend:
    pnpm --dir frontend build

# Build do frontend e das imagens Docker `api` e `web` (tag local)
build: build-frontend
    docker build -t vocab-api:local backend
    docker build -t vocab-web:local frontend

# Reimplanta em produção uma versão já publicada no GHCR (dispara o deploy.yml; requer gh autenticado)
deploy-rollback sha:
    gh workflow run deploy.yml --ref main -f sha={{sha}}

# Aplica as migrações no banco local
migrate:
    cd backend && uv run alembic upgrade head

# Gera uma migração por autogenerate (revise à mão antes de commitar)
migration msg:
    cd backend && uv run alembic revision --autogenerate -m "{{msg}}"

# Cria um usuário (senha via prompt)
create-user email:
    cd backend && uv run python -m app.cli create-user {{email}}

# CLI administrativa com o .env carregado (ex.: just cli create-invite --note "Ana")
[positional-arguments]
cli *args:
    cd backend && uv run python -m app.cli "$@"

# Cria o usuário de desenvolvimento (SEED_USER_EMAIL / SEED_USER_PASSWORD)
seed:
    cd backend && uv run python -m app.cli seed-dev

# Enfileira os termos enriquecidos com o prompt v1 (aceita --dry-run)
reenrich-legacy *args:
    cd backend && uv run python -m app.cli reenrich-legacy {{args}}

# Lint do backend (ruff check + format --check)
lint-backend:
    cd backend && uv run ruff check && uv run ruff format --check

# Lint do frontend (eslint + prettier --check)
lint-frontend:
    pnpm --dir frontend lint && pnpm --dir frontend format:check

# Type check do backend (mypy strict)
typecheck-backend:
    cd backend && uv run mypy

# Type check do frontend (tsc)
typecheck-frontend:
    pnpm --dir frontend typecheck

# Todos os testes do backend com cobertura (Docker precisa estar rodando)
test-backend:
    cd backend && uv run pytest --cov --cov-report=xml --cov-report=term

# Testes do frontend (Vitest + Testing Library + MSW)
test-frontend:
    pnpm --dir frontend test

# Testes unitários (sem Docker)
test-unit:
    cd backend && uv run pytest -m unit

# Testes de integração (Postgres via testcontainers)
test-integration:
    cd backend && uv run pytest -m integration

# Testes de API (Postgres via testcontainers + fakes)
test-api:
    cd backend && uv run pytest -m api

# Regenera o client da API (frontend/src/api/schema.d.ts) a partir do OpenAPI do backend
gen-client:
    tmp="$(mktemp --suffix .json)"; \
    trap 'rm -f "$tmp"' EXIT; \
    (cd backend && uv run python -m app.scripts.export_openapi) > "$tmp"; \
    pnpm --dir frontend exec openapi-typescript "$tmp" -o src/api/schema.d.ts

# Lint de backend e frontend
lint: lint-backend lint-frontend

# Type check de backend e frontend
typecheck: typecheck-backend typecheck-frontend

# Todos os testes (backend precisa do Docker rodando)
test: test-backend test-frontend

# Formata backend (ruff) e frontend (prettier)
format:
    cd backend && uv run ruff format && uv run ruff check --fix
    pnpm --dir frontend format
