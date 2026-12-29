# Architecture Decision Records

Decisões arquiteturais do Vocabulary Builder. Formato curto: Status, Data, Contexto, Decisão, Consequências. Nome: `NNNN-titulo-em-kebab-case.md`, numeração sequencial. Uma decisão substituída recebe o status `Substituída por NNNN`.

| ADR | Título | Status |
|---|---|---|
| [0001](0001-hosting-vps-compose-caddy.md) | Hospedagem em VPS com Docker Compose e Caddy | Aceita (Caddy substituído pelo 0013) |
| [0002](0002-postgres-on-vps-with-offsite-backup.md) | Postgres em container no VPS com backup externo | Aceita |
| [0003](0003-auth-password-server-side-sessions.md) | Autenticação por senha com sessão server-side | Aceita (cadastro e OAuth revistos pelo 0023) |
| [0004](0004-python-tooling-uv-python-314.md) | Ferramentas Python: uv e Python 3.14 | Aceita |
| [0005](0005-frontend-tooling-pnpm-node-26.md) | Ferramentas do frontend: pnpm e Node 26 LTS | Aceita |
| [0006](0006-persistence-sqlalchemy-psycopg-domain-separation.md) | Persistência: SQLAlchemy 2.0 async, psycopg 3 e separação domínio × ORM | Aceita |
| [0007](0007-backend-testing-testcontainers.md) | Estratégia de testes do backend com testcontainers | Aceita |
| [0008](0008-frontend-routing-tanstack-router.md) | Roteamento do frontend com TanStack Router | Aceita |
| [0009](0009-api-client-openapi-fetch-versioned.md) | Client da API gerado com openapi-typescript e openapi-fetch | Aceita |
| [0010](0010-docker-images-and-compose-layout.md) | Imagens Docker e organização do Compose | Aceita |
| [0011](0011-ci-cd-auto-deploy-with-rollback.md) | CI/CD com GitHub Actions, deploy automático e rollback manual | Aceita |
| [0012](0012-branching-pr-squash-merge.md) | Branching com PR e squash merge | Aceita |
| [0013](0013-shared-edge-caddy-on-host.md) | Caddy de borda compartilhado no host da VPS | Aceita |
| [0014](0014-postgres-queue-and-worker-service.md) | Fila no Postgres e serviço `worker` | Aceita (atualizada na E4, na E5 e na F-08) |
| [0015](0015-llm-provider-gemini.md) | Gemini como provedor de LLM | Aceita (atualizada na E5, na F-21 e na F-08; limite diário revisto pelo 0024) |
| [0016](0016-review-scheduling-and-session.md) | Agendamento FSRS e sessão de revisão sem estado | Aceita (atualizada na F-08, na repaginação e na F-26) |
| [0017](0017-tts-google-cloud-chirp3.md) | Google Cloud Text-to-Speech (Chirp 3 HD) para o áudio | Aceita (atualizada na E5, na F-21 e na F-08) |
| [0018](0018-audio-storage-vps-volume.md) | Áudios no disco da VPS, servidos pela API | Aceita (atualizada na E5) |
| [0019](0019-study-languages-as-courses.md) | Idiomas de estudo como cursos | Aceita |
| [0020](0020-study-days-recorded.md) | Dias estudados gravados com contador | Aceita (atualizada na F-26) |
| [0021](0021-scheduled-reminders-web-push.md) | Lembretes agendados no worker e Web Push com VAPID | Aceita (atualizada na F-26) |
| [0022](0022-account-time-zone.md) | Dia no fuso da conta | Aceita |
| [0023](0023-invite-signup-google-identity.md) | Cadastro por convite e identidade com o Google | Aceita |
| [0024](0024-ai-spending-limits.md) | Limites de gasto com IA por conta e global | Aceita |
| [0025](0025-monitoring-sentry.md) | Monitoramento com Sentry | Aceita |

## Template

```markdown
# NNNN — Título

- **Status:** Proposta | Aceita | Substituída por NNNN
- **Data:** AAAA-MM-DD

## Contexto

O problema e as forças em jogo.

## Decisão

O que foi decidido.

## Consequências

Efeitos positivos, negativos e o que passa a ser obrigatório.
```
