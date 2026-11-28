# Blueprint Técnico — Captura e lista de termos (E1)

> Entrega **E1**, funcionalidades **F-01** (captura de termos) e **F-13 básico** (organização e navegação). Derivado do [FRD](frd-term-capture.md). Este documento é autocontido: quem implementa não precisa consultar o FRD nem a especificação para executar as tarefas.

## 1. Contexto

### 1.1 O que a funcionalidade resolve

O usuário anota termos em inglês (palavras, phrasal verbs, expressões) encontrados em vídeos e textos, e as anotações ficam soltas e sem contexto. A E1 substitui essas anotações:

- **captura individual** rápida (prioridade: celular) de um termo com frase de contexto, URL da fonte, timestamp e notas;
- **importação em lote** da lista que o usuário já tem (um termo por linha, `termo` ou `termo | frase`), com prévia antes de salvar;
- **deduplicação**: o mesmo termo (após normalização) nunca é duplicado; recapturar adiciona uma nova **ocorrência**;
- **lista** com busca, quatro ordenações e carga incremental; **detalhe** com ocorrências; **edição e exclusão** de termos e ocorrências;
- **backup diário externo** do banco de produção (pré-requisito para guardar a lista real).

Não há IA nesta entrega. Termos nascem `pending`, prontos para o enriquecimento da E2.

**Conceitos:**

- **Termo**: a palavra ou expressão, uma única vez por usuário. Guarda o texto exibido, o texto normalizado (chave de deduplicação), as notas, o estado (`pending`), o tipo (vazio) e a origem.
- **Ocorrência**: cada vez que o usuário encontrou o termo. Guarda a forma exata digitada, a frase de contexto, a URL, o timestamp em segundos e a data/hora da captura. Um termo tem zero ou mais ocorrências.

### 1.2 Arquitetura relevante

PWA single-user (com `user_id` no modelo). Frontend e API na mesma origem: Caddy (imagem `web`) serve a SPA e faz proxy de `/api/*` para a `api` (FastAPI); Postgres 18 em container no VPS. Autenticação por sessão server-side em cookie `HttpOnly` (já implementada na E0).

**Backend (`backend/app/`), camadas e dependências permitidas:**

| Camada | Conteúdo | Pode depender de |
|---|---|---|
| `domain/` | Regras puras (dataclasses, funções), sem I/O | biblioteca padrão |
| `application/` | Casos de uso; usam a `AsyncSession` direto (CRUD e leituras), ports para infraestrutura | `domain/`, `ports/`, modelos ORM |
| `ports/` | `Protocol`s (`Clock`, `PasswordHasher`) | `domain/` |
| `adapters/` | Modelos ORM (`db/models/`), implementações de ports | `ports/`, `domain/`, libs |
| `api/` | Routers FastAPI e schemas Pydantic (`api/v1/schemas/`) | `application/`, `core/` |
| `core/` | Config, logging, middlewares, composition root (`container.py`) | tudo |

Padrões já existentes que esta entrega segue:

- **Sem port de repositório**: os casos de uso de `application/` recebem a `AsyncSession` e fazem as queries diretamente (como `application/auth/`). Modelos ORM nunca chegam à camada `api/`: os casos de uso devolvem dataclasses (DTOs).
- **Commit explícito** no fim de cada caso de uso (`await db.commit()`). Nos testes, cada teste roda numa transação externa com rollback e os `commit()` viram savepoints.
- **Tempo** sempre via port `Clock` (`app/ports/clock.py`, `now() -> datetime` UTC). Injetado com `ClockDep` (`app/api/deps.py`); nos testes, `FakeClock` (`tests/fakes/clock.py`, fixture `fake_clock`, começa em `2026-01-01 12:00 UTC`).
- **Usuário autenticado**: dependência `CurrentUser` (`app/api/deps.py`) devolve `AuthenticatedUser(id, email)`; 401 se não houver sessão.
- **CSRF**: o `api_v1_router` (`app/api/v1/router.py`) já aplica `verify_origin` a todos os métodos que alteram estado. Novos routers só precisam ser incluídos nele.
- **Sessão do banco**: `DbSession` (`app/api/deps.py`).
- **Modelos ORM**: `Base`, `UUIDPrimaryKeyMixin` (UUIDv7 gerado na aplicação) e `TimestampMixin` (`created_at`/`updated_at` com `server_default=now()`) em `app/adapters/db/base.py`. Naming convention de constraints: `ix_%(table_name)s_%(column_0_N_name)s`, `uq_%(table_name)s_%(column_0_N_name)s`, `ck_%(table_name)s_%(constraint_name)s`, `fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s`, `pk_%(table_name)s`. Novos modelos são exportados em `app/adapters/db/models/__init__.py` (o Alembic enxerga o metadata por lá).
- **Migrações**: Alembic em `backend/migrations/versions/`, numeradas (`0001_initial.py` é a atual, `revision = "0001"`). Geradas com `just migration "<msg>"` (autogenerate) e **revisadas à mão**.
- **API**: prefixo `/api/v1`, JSON em `snake_case`, erros no formato padrão do FastAPI (`{"detail": ...}`), operationIds `<tag>-<função>`. Após mudar rotas/schemas: `just gen-client` (o CI falha se `frontend/src/api/schema.d.ts` estiver desatualizado).

**Frontend (`frontend/src/`):**

- React + TypeScript strict + Vite; **TanStack Router** com rotas por arquivo em `routes/` (árvore gerada em `routeTree.gen.ts`, nunca editada à mão). Rotas protegidas ficam sob `routes/_authenticated/` (o layout `_authenticated.tsx` redireciona para `/login` e envolve tudo no `AppShell`).
- **TanStack Query** + `openapi-fetch` + `openapi-react-query`: `$api` em `src/api/client.ts`. Respostas não-2xx viram `ApiError(status, body)`; 401 fora das rotas de auth dispara o redirect para o login (sessão expirada, já resolvido na E0).
- Componentes chamam `$api.useQuery`/`$api.useMutation` direto; hooks em `features/<feature>/use*.ts` só quando há lógica além da chamada (invalidação, redirect).
- UI: Tailwind v4 + shadcn/ui (variante **Base UI**, `@base-ui/react`) em `components/ui/` (existem `button`, `card`, `input`, `label`, `sonner`). Novos componentes via `pnpm dlx shadcn@latest add <nome>`. Toasts com `sonner` (`<Toaster />` já está no `__root.tsx`). Mobile-first. Interface em pt-BR, texto direto nos componentes.
- Testes: Vitest + Testing Library + MSW (`openapi-msw`). Handlers padrão em `src/test/handlers.ts` (`http`, `apiError(status, detail)`), `renderWithQuery` em `src/test/render.tsx`. Arquivos `*.test.tsx` ao lado do componente.

**Infra:** VPS compartilhada; projeto compose `vocab` em `/opt/vocab` (dono: usuário `deploy`, grupo `docker`, sem sudo). `deploy/` do repositório é copiado com `rsync --delete` para `/opt/vocab/deploy/` a cada deploy (exceto `secrets/`). Configuração de produção em `/opt/vocab/.env` (inclui `POSTGRES_USER=vocab`, `POSTGRES_DB=vocab`); a tag em produção fica em `/opt/vocab/current_tag`. Runbook: `deploy/README.md`.

### 1.3 Stack e convenções

| Item | Valor |
|---|---|
| Backend | Python 3.14, uv, FastAPI, Pydantic v2, SQLAlchemy 2.0 async, psycopg 3, Alembic |
| Frontend | Node 26, pnpm, React, TS strict, Vite, TanStack Router/Query, openapi-fetch, Tailwind v4, shadcn/ui (Base UI) |
| Banco | PostgreSQL 18 (`postgres:18.7-alpine`) |
| Testes backend | pytest: `tests/unit/` (sem banco), `tests/integration/` (Postgres real via testcontainers: migrações, constraints, concorrência), `tests/api/` (app completo via `httpx.AsyncClient` + `ASGITransport`, fixtures `client`, `user`, `fake_clock` em `tests/api/conftest.py`) |
| Testes frontend | Vitest + Testing Library + MSW |
| Comandos | `just lint`, `just typecheck`, `just test`, `just test-unit`, `just test-api`, `just gen-client`, `just migrate`, `just migration "<msg>"` |

Convenções: código, nomes, endpoints e commits em inglês; documentação e interface em pt-BR; tabelas no plural em `snake_case`; arquivos TS: componentes `PascalCase.tsx`, hooks `useX.ts`, demais `kebab-case.ts`; testes `test_*.py` e `*.test.ts(x)`; comentários só para o *porquê* não óbvio. Commits seguem Conventional Commits em inglês e exigem aprovação do usuário (ver `CLAUDE.md`).

### 1.4 Premissas técnicas adotadas

1. **Validação de negócio no domínio, com códigos de erro.** Os schemas Pydantic de request têm apenas limites de segurança amplos; as regras (obrigatoriedade, limites do FRD, formato de URL e timestamp) ficam em `domain/terms.py` e produzem um código (`TermErrorCode`). A API devolve o código; o frontend o traduz para a mensagem em pt-BR. O mesmo código serve à captura, à edição e aos motivos por linha da prévia do lote. O frontend não replica a normalização.
2. **Concorrência na captura** resolvida com `INSERT … ON CONFLICT DO NOTHING` + `SELECT … FOR UPDATE` (seção 5).
3. **Lote em duas chamadas**: prévia (não grava) e confirmação (transação única, tudo ou nada), ambas recebendo o texto colado.
4. **Paginação por offset** (`limit`/`offset`) com `total`; o frontend usa `useInfiniteQuery` e um botão "Carregar mais".
5. **Busca com `ILIKE`**, sem índice trigram (volume esperado: ~1000 termos).
6. **Colunas apenas do que a E1 usa**, mais `status`, `term_type` e `origin` (exigidos pela RN-004). `cefr_level`, `frequency_rank` e `source_title` entram nas entregas que os usam.
7. **Enums como `varchar` + `CHECK`** com todos os valores do modelo de domínio (mais simples de evoluir que enum nativo do Postgres).
8. **Navegação**: `/` passa a ser a lista de termos; botão "+" fixo leva à captura.
9. **Storage do backup: Cloudflare R2** (decidido; resolve a questão em aberto do FRD e do ADR 0002). Retenção por regras de lifecycle do bucket.
10. **Sem testes E2E (Playwright) nesta entrega** (decisão do usuário): cobertura por testes de API no backend e de componente no frontend.

## 2. Modelos de Dados

Migração `backend/migrations/versions/0002_terms.py` (`revision = "0002"`, `down_revision = "0001"`). `downgrade` remove `occurrences` e depois `terms`.

### 2.1 `terms` — modelo `Term` (`app/adapters/db/models/term.py`)

`class Term(UUIDPrimaryKeyMixin, TimestampMixin, Base)`, `__tablename__ = "terms"`.

| Coluna | Tipo SQL | Nulo | Default | Restrições | Origem |
|---|---|---|---|---|---|
| `id` | `uuid` | não | UUIDv7 (aplicação) | PK `pk_terms` | — |
| `user_id` | `uuid` | não | — | FK `fk_terms_user_id_users` → `users.id` `ON DELETE CASCADE` | RN-012 |
| `text` | `varchar(200)` | não | — | texto exibido (RN-003) | RF-001, RF-011 |
| `normalized_text` | `varchar(200)` | não | — | `UNIQUE (user_id, normalized_text)` → `uq_terms_user_id_normalized_text` | RN-001, RN-002 |
| `notes` | `text` | sim | — | `CHECK (char_length(notes) <= 2000)` → `ck_terms_notes_length` | RF-001, RN-006 |
| `status` | `varchar(16)` | não | `'pending'` (server default) | `CHECK (status IN ('pending','enriching','ready','failed'))` → `ck_terms_status` | RN-004 |
| `term_type` | `varchar(16)` | sim | — | `CHECK (term_type IN ('word','phrasal_verb','idiom','collocation','slang','acronym','other'))` → `ck_terms_term_type` | RN-004 |
| `origin` | `varchar(24)` | não | — | `CHECK (origin IN ('manual','bulk_import','frequency_list','video_extraction','journal'))` → `ck_terms_origin` | RN-004 |
| `created_at` | `timestamptz` | não | `now()` | gravado explicitamente com `clock.now()` pelos casos de uso | RF-007, RF-009, RN-010 |
| `updated_at` | `timestamptz` | não | `now()` | `onupdate=now()` (mixin) | — |

- O índice único `(user_id, normalized_text)` também atende o filtro por usuário da lista.
- Relacionamento: `occurrences: Mapped[list["Occurrence"]] = relationship(back_populates="term", passive_deletes=True, order_by=...)` (opcional; os casos de uso podem consultar ocorrências diretamente).
- No modelo, os valores de enum ficam em constantes/`StrEnum` em `domain/terms.py` (`TermStatus`, `TermOrigin`, `TermType`); o ORM usa `String` e os `CheckConstraint` montam a lista a partir delas.

### 2.2 `occurrences` — modelo `Occurrence` (`app/adapters/db/models/occurrence.py`)

`class Occurrence(UUIDPrimaryKeyMixin, Base)`, `__tablename__ = "occurrences"` (sem `TimestampMixin`: a data relevante é `captured_at`).

| Coluna | Tipo SQL | Nulo | Restrições | Origem |
|---|---|---|---|---|
| `id` | `uuid` | não | PK `pk_occurrences` | — |
| `term_id` | `uuid` | não | FK `fk_occurrences_term_id_terms` → `terms.id` `ON DELETE CASCADE`; índice `ix_occurrences_term_id` | RF-012 |
| `original_text` | `varchar(200)` | não | forma digitada, só sem espaços nas pontas; não editável | RN-005 |
| `context_sentence` | `varchar(1000)` | sim | — | RF-001, RF-013 |
| `source_url` | `varchar(2048)` | sim | — | RF-001, RF-013 |
| `source_timestamp_seconds` | `integer` | sim | `CHECK (source_timestamp_seconds >= 0)` → `ck_occurrences_source_timestamp_non_negative` | RF-001, RN-011 |
| `captured_at` | `timestamptz` | não | gravado com `clock.now()`; não editável | RN-005, RN-010 |

Não há `user_id` em `occurrences`: o isolamento por usuário é feito pelo join com `terms` (RN-012).

### 2.3 Estruturas de domínio (`app/domain/terms.py`)

```python
class TermStatus(StrEnum): PENDING="pending"; ENRICHING="enriching"; READY="ready"; FAILED="failed"
class TermOrigin(StrEnum): MANUAL="manual"; BULK_IMPORT="bulk_import"; FREQUENCY_LIST="frequency_list"; VIDEO_EXTRACTION="video_extraction"; JOURNAL="journal"
class TermType(StrEnum): WORD="word"; PHRASAL_VERB="phrasal_verb"; IDIOM="idiom"; COLLOCATION="collocation"; SLANG="slang"; ACRONYM="acronym"; OTHER="other"

class TermErrorCode(StrEnum):
    TERM_REQUIRED = "term_required"          # "Informe o termo."
    TERM_NO_ALNUM = "term_no_alnum"          # "O termo precisa ter ao menos uma letra ou número."
    TOO_LONG = "too_long"                    # "<Campo> aceita até <N> caracteres." (field, max)
    INVALID_URL = "invalid_url"              # "Informe uma URL começando com http:// ou https://."
    INVALID_TIMESTAMP = "invalid_timestamp"  # "Use o formato ss, mm:ss ou h:mm:ss."
    NOTES_OVERFLOW = "notes_overflow"        # "As notas do termo ultrapassariam 2000 caracteres. Edite as notas existentes."
    BATCH_TOO_LARGE = "batch_too_large"      # "O lote aceita até 1000 linhas. Divida a lista em partes."
    NO_VALID_LINES = "no_valid_lines"        # "Nenhuma linha válida para importar."

@dataclass(frozen=True)
class TermValidationError(Exception):
    code: TermErrorCode
    field: str | None = None   # "term" | "context_sentence" | "source_url" | "source_timestamp" | "notes" | "text"(lote)
    max: int | None = None

@dataclass(frozen=True)
class ValidatedCapture:
    original_text: str            # term.strip()
    display_text: str             # RN-003
    normalized_text: str          # RN-001
    context_sentence: str | None
    source_url: str | None
    source_timestamp_seconds: int | None
    notes: str | None

@dataclass(frozen=True)
class OccurrenceFields:          # resultado de validate_occurrence_fields (edição de ocorrência)
    context_sentence: str | None
    source_url: str | None
    source_timestamp_seconds: int | None

class LineStatus(StrEnum): NEW="new"; EXISTING="existing"; INVALID="invalid"

@dataclass(frozen=True)
class BulkLine:
    line_number: int              # 1-based, contando todas as linhas do texto (inclusive em branco)
    term: str                     # parte antes do primeiro "|", sem espaços nas pontas
    context_sentence: str | None
    capture: ValidatedCapture | None   # None se inválida
    error: TermValidationError | None

@dataclass(frozen=True)
class ClassifiedLine:
    line: BulkLine
    status: LineStatus
    duplicate_in_batch: bool
```

Constantes: `TERM_MAX = 200`, `CONTEXT_MAX = 1000`, `URL_MAX = 2048`, `NOTES_MAX = 2000`, `BATCH_MAX_LINES = 1000`.

### 2.4 Mapeamento campo → requisito

| Campo de entrada (FRD §5) | Destino | Requisito |
|---|---|---|
| `term` | `terms.text`, `terms.normalized_text`, `occurrences.original_text` | RF-001, RN-001–RN-003, RN-005 |
| `context_sentence` | `occurrences.context_sentence` | RF-001, RF-004, RF-013 |
| `source_url` | `occurrences.source_url` | RF-001, RF-013 |
| `source_timestamp` (texto) | `occurrences.source_timestamp_seconds` | RF-001, RF-013, RN-011 |
| `notes` | `terms.notes` | RF-001, RF-002, RN-006, RF-011 |
| texto colado do lote | linhas → captura (origem `bulk_import`) | RF-004–RF-006, RN-007 |
| estado `pending` | `terms.status` | RN-004, FRD §6 |

## 3. Componentes e Módulos

### 3.1 Backend — novos

| Arquivo | Responsabilidade | Requisitos |
|---|---|---|
| `app/domain/terms.py` | Enums, erros, `normalize_term`, `display_text`, `parse_timestamp`, `timestamp_from_youtube_url`, `validate_url`, `validate_term_text`, `validate_capture`, `validate_occurrence_fields`, `append_notes`, `parse_bulk_text`, `classify_batch`, `unify_quotes` | RN-001–RN-003, RN-005–RN-007, RN-011, FRD §5 e §7 |
| `app/adapters/db/models/term.py` | Modelo `Term` | §2.1 |
| `app/adapters/db/models/occurrence.py` | Modelo `Occurrence` | §2.2 |
| `migrations/versions/0002_terms.py` | Tabelas, constraints, índice | §2 |
| `app/application/terms/__init__.py` | — | — |
| `app/application/terms/dto.py` | `TermRef`, `CaptureResult`, `BulkPreview`, `BulkSummary`, `TermListItem`, `TermPage`, `OccurrenceView`, `TermDetail` | — |
| `app/application/terms/errors.py` | `TermNotFound`, `OccurrenceNotFound`, `TermConflict(existing: TermRef)` | FRD §7 |
| `app/application/terms/capture.py` | `capture_term` | RF-001, RF-002, RN-004–RN-006 |
| `app/application/terms/bulk_import.py` | `preview_bulk_import`, `confirm_bulk_import` | RF-004–RF-006 |
| `app/application/terms/list_terms.py` | `list_terms` | RF-007–RF-009, RN-010 |
| `app/application/terms/get_term.py` | `get_term` | RF-010 |
| `app/application/terms/update_term.py` | `update_term` | RF-011, RN-008 |
| `app/application/terms/delete_term.py` | `delete_term` | RF-012 |
| `app/application/terms/update_occurrence.py` | `update_occurrence` | RF-013, RN-011 |
| `app/application/terms/delete_occurrence.py` | `delete_occurrence` | RF-014, RN-009 |
| `app/api/v1/schemas/terms.py` | Schemas de request/response e de erro | §4 |
| `app/api/v1/terms.py` | Router `/terms` (tag `terms`) | §4 |
| `app/api/v1/errors.py` | Exception handlers: `TermValidationError` → 422, `TermNotFound`/`OccurrenceNotFound` → 404, `TermConflict` → 409; `register_term_error_handlers(app)` | FRD §7 |
| `tests/unit/test_terms_domain.py` | Testes do domínio | — |
| `tests/integration/test_terms_schema.py` | Constraints, cascade, concorrência | — |
| `tests/api/test_terms_capture.py`, `test_terms_bulk.py`, `test_terms_list.py`, `test_terms_detail.py`, `test_occurrences.py` | Testes de endpoint | — |
| `tests/factories.py` (ou fixture em `tests/api/conftest.py`) | Helpers `make_term(db, user, text=..., created_at=..., occurrences=[...])` para montar cenários via ORM | — |

### 3.2 Backend — alterados

| Arquivo | Alteração |
|---|---|
| `app/adapters/db/models/__init__.py` | Exportar `Term` e `Occurrence` |
| `app/api/v1/router.py` | `api_v1_router.include_router(terms.router)` |
| `app/main.py` | Chamar `register_term_error_handlers(app)` em `create_app` |
| `tests/api/conftest.py` | Fixture `other_user` (segundo usuário, para testes de isolamento) |

### 3.3 Frontend — novos

| Arquivo | Responsabilidade | Requisitos |
|---|---|---|
| `src/routes/_authenticated/capture.tsx` | Rota fina da captura | RF-001–RF-003 |
| `src/routes/_authenticated/import.tsx` | Rota fina da importação | RF-004–RF-006 |
| `src/routes/_authenticated/terms/$termId.tsx` | Rota fina do detalhe | RF-010–RF-014 |
| `src/features/terms/CaptureForm.tsx` | Formulário de captura; limpa e refoca após salvar; toast com link | RF-001–RF-003 |
| `src/features/terms/useCaptureTerm.ts` | Mutation + invalidação da lista e do detalhe | RF-001, RF-002 |
| `src/features/terms/TermList.tsx` | Lista com carga incremental, estados vazios | RF-007 |
| `src/features/terms/TermListToolbar.tsx` | Busca (debounce 300 ms) e seleção de ordenação, sincronizadas com os search params | RF-008, RF-009 |
| `src/features/terms/BulkImport.tsx` | Textarea → prévia (tabela + totais) → confirmação → resumo | RF-004–RF-006 |
| `src/features/terms/TermDetail.tsx` | Texto, notas, ocorrências; ações de edição/exclusão | RF-010, RF-012, RF-014 |
| `src/features/terms/TermEditForm.tsx` | Edição de texto e notas; trata 409 | RF-011, RN-008 |
| `src/features/terms/OccurrenceItem.tsx` | Exibição de uma ocorrência + editar/excluir | RF-010, RF-013, RF-014 |
| `src/features/terms/OccurrenceEditForm.tsx` | Edição de frase, URL e timestamp | RF-013 |
| `src/features/terms/ConfirmDialog.tsx` | Wrapper do `AlertDialog` para exclusões | RF-012, RF-014 |
| `src/features/terms/error-messages.ts` | Código de erro → mensagem pt-BR; nomes de campo em pt-BR; extração do erro de um `ApiError` | FRD §7 |
| `src/features/terms/format.ts` | `formatTimestamp(seconds)`, `formatDate(iso)` (pt-BR) | RF-010 |
| `src/features/terms/search-params.ts` | `validateTermListSearch` (`q: string`, `sort: TermSort`, com defaults) | RF-008, RF-009 |
| `src/components/ui/{textarea,alert-dialog,select,badge}.tsx` | shadcn via CLI | — |
| Testes `*.test.tsx`/`*.test.ts` ao lado de cada componente/utilitário | — | — |

### 3.4 Frontend — alterados

| Arquivo | Alteração |
|---|---|
| `src/routes/_authenticated/index.tsx` | Passa a renderizar a lista de termos (`validateSearch` com `q` e `sort`); `HealthStatus` sai da home (o componente continua existindo) |
| `src/components/layout/AppShell.tsx` | Links "Termos" (`/`) e "Importar" (`/import`) no header; botão flutuante "+" (`aria-label="Capturar termo"`) fixo no canto inferior direito, levando a `/capture`, oculto na própria `/capture` |
| `src/test/handlers.ts` | Handlers padrão de `GET /api/v1/terms` (lista vazia) |
| `src/api/schema.d.ts`, `src/routeTree.gen.ts` | Regenerados (`just gen-client`, plugin do router); nunca editados à mão |

### 3.5 Infra e documentação

| Arquivo | Responsabilidade | Requisitos |
|---|---|---|
| `deploy/backup.sh` | Dump → validação → criptografia → upload → ping | RF-015 |
| `deploy/backup.env.example` | Variáveis do backup (sem valores reais) | RF-015 |
| `deploy/systemd/vocab-backup.service`, `vocab-backup.timer` | Execução diária | RF-015 |
| `deploy/restore-test.sh` | Restore de teste local em container descartável | RF-015 |
| `deploy/README.md` | Seção 6 (backup e restore), layout do VPS | RF-015 |
| `docs/adr/0002-postgres-on-vps-with-offsite-backup.md` | Registrar R2 e retenção por lifecycle | — |
| `docs/scaffolding-specification.md` | §11.5 (layout) e §11.7 (R2, lifecycle, restore-test) | — |
| `docs/term-capture/frd-term-capture.md` | Questão em aberto 1 marcada como resolvida (R2) | — |
| `docs/project-overview.md` | §9.2: `normalized_text` referencia a regra de normalização (RN-001 do FRD) | — |

## 4. Interfaces

### 4.1 Formato de erro

Erros de negócio usam o formato padrão do FastAPI com `detail` estruturado:

```json
{ "detail": { "code": "too_long", "field": "context_sentence", "max": 1000 } }
{ "detail": { "code": "term_conflict", "existing_term": { "id": "…", "text": "give up" } } }
{ "detail": { "code": "term_not_found" } }
```

Schemas (`api/v1/schemas/terms.py`):

```python
ErrorCode = Literal["term_required","term_no_alnum","too_long","invalid_url","invalid_timestamp",
                    "notes_overflow","batch_too_large","no_valid_lines",
                    "term_not_found","occurrence_not_found","term_conflict"]

class TermRef(BaseModel): id: uuid.UUID; text: str
class ErrorInfo(BaseModel):
    code: ErrorCode
    field: str | None = None
    max: int | None = None
    existing_term: TermRef | None = None
class ErrorResponse(BaseModel): detail: ErrorInfo
```

Cada rota declara `responses={422: {"model": ErrorResponse}, 404: {...}, 409: {...}}` conforme aplicável, para o client gerado tipar o corpo. O 422 de validação de tipos do próprio FastAPI (JSON malformado, tipo errado) continua existindo e é tratado no frontend como erro genérico.

Exception handlers (`api/v1/errors.py`): `TermValidationError` → 422 `{code, field, max}`; `TermNotFound` → 404 `term_not_found`; `OccurrenceNotFound` → 404 `occurrence_not_found`; `TermConflict` → 409 `term_conflict` + `existing_term`.

Limites de segurança nos schemas de request (`Field(max_length=...)`): campos de texto 10 000; `text` do lote 2 000 000. Excedê-los gera o 422 padrão do FastAPI (não há caso de uso legítimo para isso).

### 4.2 Endpoints (todos sob `/api/v1`, todos exigem `CurrentUser`; os que alteram estado passam pelo `verify_origin`)

#### `POST /terms` — capturar termo (RF-001, RF-002)

- **Entrada** (`CaptureRequest`): `term: str`, `context_sentence: str | None = None`, `source_url: str | None = None`, `source_timestamp: str | None = None`, `notes: str | None = None`.
- **Saída** 201 (`CaptureResponse`): `{ "created": bool, "term": {"id", "text"}, "occurrence_id": uuid }`. `created=false` quando o termo já existia (o frontend mostra o aviso com link).
- **Comportamento**: `validate_capture` → `capture_term` (seção 6.6). Toda chamada bem-sucedida cria uma ocorrência.
- **Erros**: 422 `term_required`, `term_no_alnum`, `too_long` (term/context_sentence/source_url/notes), `invalid_url`, `invalid_timestamp`, `notes_overflow`. Em qualquer erro nada é salvo.

#### `POST /terms/bulk/preview` — prévia da importação (RF-004)

- **Entrada** (`BulkRequest`): `{ "text": str }`.
- **Saída** 200 (`BulkPreviewResponse`):
  ```json
  { "lines": [ { "line_number": 3, "term": "give up", "context_sentence": "…", "status": "new|existing|invalid",
                 "duplicate_in_batch": false, "error": null | {"code","field","max"} } ],
    "totals": { "new": 10, "existing": 4, "invalid": 1 } }
  ```
  Linhas em branco não aparecem. Nada é gravado.
- **Erros**: 422 `batch_too_large` (mais de 1000 linhas não vazias).

#### `POST /terms/bulk` — confirmar importação (RF-005, RF-006)

- **Entrada**: `{ "text": str }` (o mesmo texto da prévia).
- **Saída** 200 (`BulkSummaryResponse`): `{ "terms_created": int, "occurrences_added": int, "lines_ignored": int }`. `occurrences_added` conta as ocorrências em termos que já existiam (no banco ou criados por linha anterior do mesmo lote), coerente com `totals.existing` da prévia.
- **Comportamento**: reaplica as regras sobre o estado atual do banco, numa única transação (seção 6.7).
- **Erros**: 422 `batch_too_large`, `no_valid_lines`. Falha inesperada → 500 com rollback total.

#### `GET /terms` — listar (RF-007, RF-008, RF-009)

- **Query**: `q: str | None` (máx. 200), `sort: Literal["recent","last_seen","alpha","occurrences"] = "recent"`, `limit: int = 50` (1–100), `offset: int = 0` (≥ 0).
- **Saída** 200 (`TermPageResponse`): `{ "items": [ {"id","text","occurrence_count","created_at","last_seen_at"} ], "total": int }`.
- **Erros**: 422 padrão do FastAPI para parâmetros fora do domínio.

#### `GET /terms/{term_id}` — detalhe (RF-010)

- **Saída** 200 (`TermDetailResponse`): `{ "id", "text", "notes", "created_at", "occurrences": [ {"id","original_text","context_sentence","source_url","source_timestamp_seconds","captured_at"} ] }`, ocorrências por `captured_at DESC, id DESC`.
- **Erros**: 404 `term_not_found` (inclui termo de outro usuário, RN-012).

#### `PATCH /terms/{term_id}` — editar termo (RF-011)

- **Entrada** (`TermUpdateRequest`): `term: str | None`, `notes: str | None` — só os campos **presentes** no corpo são alterados (`model_fields_set`); `notes: null` ou vazio limpa as notas; `term: null` é tratado como `term_required`.
- **Saída** 200: `TermDetailResponse`.
- **Erros**: 404 `term_not_found`; 422 `term_required`, `term_no_alnum`, `too_long` (term, notes); 409 `term_conflict` com `existing_term`.

#### `DELETE /terms/{term_id}` — excluir termo (RF-012)

- **Saída** 204. Ocorrências removidas em cascata.
- **Erros**: 404 `term_not_found`.

#### `PUT /terms/{term_id}/occurrences/{occurrence_id}` — editar ocorrência (RF-013)

- **Entrada** (`OccurrenceUpdateRequest`): `context_sentence: str | None`, `source_url: str | None`, `source_timestamp: str | None` (substituição completa dos três campos).
- **Saída** 200 (`OccurrenceResponse`).
- **Comportamento**: `validate_occurrence_fields` (mesmas validações e RN-011 da captura); `original_text` e `captured_at` não mudam.
- **Erros**: 404 `term_not_found` / `occurrence_not_found` (a ocorrência precisa pertencer ao termo, e o termo ao usuário); 422 `too_long`, `invalid_url`, `invalid_timestamp`.

#### `DELETE /terms/{term_id}/occurrences/{occurrence_id}` — excluir ocorrência (RF-014)

- **Saída** 204. O termo permanece, mesmo sem ocorrências (RN-009).
- **Erros**: 404 `term_not_found` / `occurrence_not_found`.

### 4.3 Telas (frontend)

| Rota | Tela | Comportamento |
|---|---|---|
| `/` (`_authenticated/index.tsx`) | Lista | Search params `q` (string, default `""`) e `sort` (default `recent`), validados por `validateTermListSearch` (valores desconhecidos caem no default). Toolbar: campo de busca (debounce 300 ms, atualiza `q` com `replace: true`) e `Select` de ordenação ("Mais recentes", "Visto por último", "Alfabética", "Mais ocorrências"). Itens: texto (link para o detalhe), "N ocorrências", data de criação. `$api.useInfiniteQuery("get", "/api/v1/terms", …)` com `pageParamName: "offset"`, `limit=50`, `getNextPageParam` = soma dos itens carregados se `< total`. Botão "Carregar mais". Estados: carregando; erro; sem termos e sem busca → "Você ainda não tem termos." com botões "Capturar termo" e "Importar lista"; com busca e sem resultado → "Nenhum termo encontrado." |
| `/capture` | Captura | Campos: Termo (autofocus, `autoCapitalize="none"`, `autoCorrect="off"`, `spellCheck={false}`, `maxLength=200`, obrigatório), Frase de contexto (textarea, 1000), URL da fonte (`type="url"`, `inputMode="url"`, 2048), Timestamp (placeholder `mm:ss`), Notas (textarea, 2000). Envio: campos vazios viram `null`. Sucesso: limpa o formulário, refoca o Termo, toast "Termo salvo." (`created`) ou "Termo já existia; nova ocorrência adicionada." com ação "Ver termo" → `/terms/$termId`. Erro 422: mensagem no campo indicado (`field`) ou geral. Botão desabilitado durante o envio. |
| `/import` | Importação | Textarea + instrução do formato (`termo` ou `termo \| frase`, um por linha). "Pré-visualizar" → tabela/lista por linha (nº, termo, frase, `Badge` Novo / Já existe / Inválida + motivo; "repetido no lote" quando `duplicate_in_batch`), totais. Editar o texto descarta a prévia. "Importar" desabilitado se não houver linha válida, com a mensagem "Nenhuma linha válida para importar.". Após confirmar: resumo ("N termos criados, M ocorrências adicionadas a termos existentes, K linhas ignoradas") + link para a lista. 422 `batch_too_large` → mensagem do FRD. Falha (5xx/rede) → "Não foi possível importar. Nenhum termo foi salvo; tente novamente." |
| `/terms/$termId` | Detalhe | Texto, notas (com quebras de linha preservadas), lista de ocorrências (forma original, frase, link da fonte em nova aba com `rel="noopener noreferrer"`, timestamp formatado, data de captura). Ações: "Editar" (abre `TermEditForm` no lugar), "Excluir" (`ConfirmDialog`: "Excluir *X* e suas *N* ocorrências?" → `DELETE` → toast + navega para `/`). Por ocorrência: "Editar" (`OccurrenceEditForm` inline) e "Excluir" (`ConfirmDialog`: "Excluir esta ocorrência?"). 404 → "Termo não encontrado." com link para a lista. 409 na edição → "Já existe o termo *Y*." com link para `/terms/<id>`. 404 de ocorrência → toast "Ocorrência não encontrada." e recarrega o detalhe. |

Invalidação de cache (TanStack Query; chaves do `openapi-react-query` são `[método, path, init]`): após captura, importação, edição ou exclusão, invalidar `["get", "/api/v1/terms"]` (lista) e, quando aplicável, `["get", "/api/v1/terms/{term_id}"]` (detalhe).

`error-messages.ts`:

```ts
const FIELD_LABELS = { term: "Termo", context_sentence: "Frase de contexto", source_url: "URL da fonte",
                       source_timestamp: "Timestamp", notes: "Notas" };
messageFor({code, field, max}):
  term_required      → "Informe o termo."
  term_no_alnum      → "O termo precisa ter ao menos uma letra ou número."
  too_long           → `${FIELD_LABELS[field]} aceita até ${max} caracteres.`
  invalid_url        → "Informe uma URL começando com http:// ou https://."
  invalid_timestamp  → "Use o formato ss, mm:ss ou h:mm:ss."
  notes_overflow     → "As notas do termo ultrapassariam 2000 caracteres. Edite as notas existentes."
  batch_too_large    → "O lote aceita até 1000 linhas. Divida a lista em partes."
  no_valid_lines     → "Nenhuma linha válida para importar."
  term_not_found     → "Termo não encontrado."
  occurrence_not_found → "Ocorrência não encontrada."
  term_conflict      → `Já existe o termo ${existing_term.text}.`
  (desconhecido)     → "Não foi possível concluir a operação. Tente novamente."
extractApiError(error: unknown): ErrorInfo | undefined   // lê ApiError.body.detail se tiver "code"
```

`format.ts`: `formatTimestamp(s)` → `h:mm:ss` se `s ≥ 3600`, senão `m:ss` (ex.: 222 → `3:42`; 3725 → `1:02:05`); `formatDate(iso)` → `Intl.DateTimeFormat("pt-BR", { dateStyle: "short" })` (com hora no detalhe da ocorrência: `timeStyle: "short"`).

### 4.4 Backup (scripts)

#### `deploy/backup.sh` (executado pelo `vocab-backup.service` como `deploy`)

- **Entrada**: `/opt/vocab/backup.env` (caminho sobrescrevível por `BACKUP_ENV_FILE`), com:
  - `RCLONE_REMOTE` — ex.: `r2:vocab-backups` (aceita caminho local, útil em teste);
  - `AGE_RECIPIENTS_FILE` — ex.: `/opt/vocab/backup/age-recipients.txt` (chave pública);
  - `HC_PING_URL` — URL de ping do Healthchecks.io (vazia = sem ping, útil em teste);
  - `COMPOSE_FILE_PATH` (default `/opt/vocab/deploy/compose.prod.yaml`), `APP_ENV_FILE` (default `/opt/vocab/.env`), `WORK_DIR` (default `/opt/vocab/backup/tmp`).
  - `POSTGRES_USER` e `POSTGRES_DB` são lidos do `APP_ENV_FILE`.
- **Saída**: `daily/YYYY-MM-DD.dump.age` no remote; no dia 1 de cada mês, também `monthly/YYYY-MM.dump.age`. Pings `/start`, sucesso e `/fail`. Código de saída ≠ 0 em falha.
- **Erros**: qualquer comando com falha (`set -euo pipefail`) → `trap` envia `/fail`, remove temporários e sai com erro.

#### `deploy/restore-test.sh <arquivo.dump.age> <identidade-age>` (máquina local)

- Descriptografa, sobe `postgres:18.7-alpine` descartável (nome único, sem porta publicada), restaura com `pg_restore --no-owner`, imprime as contagens de `users`, `terms`, `occurrences` e o `alembic_version`, e remove o container (`trap`).

## 5. Gestão de Estado

### 5.1 Estado do termo

`terms.status` nasce `pending` (server default e valor explícito no insert) e **não muda na E1**. As transições `pending → enriching → ready | failed` pertencem à E2. O estado não é exposto na API nem exibido.

### 5.2 Ciclo de vida

| Entidade | Ação | Implementação |
|---|---|---|
| Termo | Captura/lote com normalizado inédito | `INSERT` com `status='pending'`, `origin` = `manual`/`bulk_import`, `created_at = clock.now()` + 1 ocorrência |
| Termo | Captura/lote com normalizado existente | Termo inalterado (exceto `notes` anexadas na captura individual) + 1 ocorrência; `origin` não muda |
| Termo | Edição | `UPDATE text`, `normalized_text`, `notes`; bloqueado em colisão |
| Termo | Exclusão | `DELETE` do termo; `ON DELETE CASCADE` remove ocorrências |
| Ocorrência | Edição | `UPDATE` de `context_sentence`, `source_url`, `source_timestamp_seconds` |
| Ocorrência | Exclusão | `DELETE`; termo permanece |

### 5.3 Concorrência

- **Duas capturas simultâneas do mesmo termo novo**: ambas executam `INSERT … ON CONFLICT (user_id, normalized_text) DO NOTHING RETURNING id`. A segunda bloqueia até a primeira terminar e não insere nada; em seguida faz `SELECT … FOR UPDATE` e encontra o termo já commitado (READ COMMITTED). Resultado: um termo, duas ocorrências; uma resposta `created=true`, outra `created=false`. Nenhuma falha.
- **Anexação de notas concorrente**: o `SELECT … FOR UPDATE` serializa as atualizações; nenhuma nota se perde.
- **Edição com colisão concorrente**: verificação prévia + captura de `IntegrityError` com `uq_terms_user_id_normalized_text` (rollback e `TermConflict` com o termo encontrado após o rollback).
- **Lote**: o `INSERT … ON CONFLICT DO NOTHING` em conjunto torna a confirmação segura mesmo que outra aba crie um termo do lote entre a prévia e a confirmação; o resumo vem do que de fato foi inserido.
- **Excluído em outra aba**: operações sobre termo/ocorrência inexistente devolvem 404.

## 6. Lógica de Negócio

Tudo em `app/domain/terms.py` é puro (sem I/O), testado em `tests/unit/`. Os casos de uso em `app/application/terms/` fazem o I/O.

### 6.1 Normalização e texto exibido (RN-001, RN-003)

```python
_WS = re.compile(r"\s+")
_QUOTES = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"'})

def collapse_ws(s: str) -> str:      return _WS.sub(" ", s.strip())
def unify_quotes(s: str) -> str:     return s.translate(_QUOTES)
def display_text(raw: str) -> str:   return collapse_ws(raw)

def _is_edge_char(c: str) -> bool:
    return c.isspace() or unicodedata.category(c).startswith("P")

def normalize_term(raw: str) -> str:
    s = collapse_ws(raw).lower()                     # passos 1–3
    s = unify_quotes(s)                              # passo 4
    start, end = 0, len(s)                           # passo 5: pontuação (e espaços) nas pontas
    while start < end and _is_edge_char(s[start]): start += 1
    while end > start and _is_edge_char(s[end - 1]): end -= 1
    s = s[start:end]
    if s.startswith("to ") and s[3:].strip():        # passo 6
        s = s[3:].strip()
    return s
```

Exemplos obrigatórios nos testes: `"  Give   Up! "` → `give up`; `"\"break a leg\""` → `break a leg`; `"to give up"` → `give up`; `"to"` → `to`; `"To  Give Up"` → `give up`; `"don’t"` → `don't`; `"well-known"` → `well-known`; `"!!!"` → `""`; `"gave up"` ≠ `"give up"`; `display_text("  Give   Up! ")` → `Give Up!`.

### 6.2 Validação do texto do termo (RN-002, FRD §5 e §7)

```python
def validate_term_text(raw: str | None, field: str = "term") -> tuple[str, str, str]:
    stripped = (raw or "").strip()
    if not stripped:                         raise TermValidationError(TERM_REQUIRED, field)
    if len(stripped) > TERM_MAX:             raise TermValidationError(TOO_LONG, field, TERM_MAX)
    normalized = normalize_term(stripped)
    if not any(c.isalnum() for c in normalized):
        raise TermValidationError(TERM_NO_ALNUM, field)
    return stripped, display_text(stripped), normalized   # (original, display, normalized)
```

O teste "sem nenhuma letra ou número" cobre o normalizado vazio da RN-002 e também casos como `$`, que normalizam para texto não vazio sem conteúdo alfanumérico (decisão confirmada com o usuário).

### 6.3 Timestamp (RF-001, RN-011)

```python
_TS = [re.compile(r"^(\d{1,6})$"),                         # ss
       re.compile(r"^(\d{1,4}):(\d{1,2})$"),               # mm:ss   (ss ≤ 59)
       re.compile(r"^(\d{1,3}):(\d{1,2}):(\d{1,2})$")]     # h:mm:ss (mm, ss ≤ 59)

def parse_timestamp(raw: str | None) -> int | None:
    s = (raw or "").strip()
    if not s: return None
    m = match_any(_TS, s) or raise INVALID_TIMESTAMP(field="source_timestamp")
    parts = [int(g) for g in m.groups()]
    if any(p > 59 for p in parts[1:]): raise INVALID_TIMESTAMP
    return sum(p * 60 ** i for i, p in enumerate(reversed(parts)))

_YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
_YT_T = re.compile(r"^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?$")

def timestamp_from_youtube_url(url: str | None) -> int | None:
    if not url: return None
    parsed = urlsplit(url)
    if parsed.hostname not in _YT_HOSTS: return None
    t = parse_qs(parsed.query).get("t", [""])[0]
    m = _YT_T.match(t)
    if not t or not m or not any(m.groups()): return None
    h, mi, s = (int(g or 0) for g in m.groups())
    return h * 3600 + mi * 60 + s

def resolve_timestamp(explicit_raw, url) -> int | None:
    explicit = parse_timestamp(explicit_raw)
    return explicit if explicit is not None else timestamp_from_youtube_url(url)
```

Exemplos: `222` → 222; `3:42` → 222; `1:02:05` → 3725; `75:30` → 4530; `1:75` → erro; `abc` → erro; `https://www.youtube.com/watch?v=x&t=222s` → 222; `https://youtu.be/x?t=3m42s` → 222; `t=1h2m3s` → 3723; URL não YouTube com `t` → `None`; explícito `10` + URL com `t=222` → 10.

### 6.4 URL e campos opcionais

```python
def clean_optional(raw: str | None) -> str | None:
    s = (raw or "").strip()
    return s or None

def validate_url(raw: str | None) -> str | None:
    s = clean_optional(raw)
    if s is None: return None
    if len(s) > URL_MAX: raise TOO_LONG("source_url", URL_MAX)
    p = urlsplit(s)
    if p.scheme.lower() not in {"http", "https"} or not p.netloc or any(c.isspace() for c in s):
        raise INVALID_URL("source_url")
    return s

def validate_optional_text(raw, field, max_len) -> str | None:
    s = clean_optional(raw)
    if s is not None and len(s) > max_len: raise TOO_LONG(field, max_len)
    return s
```

### 6.5 Captura validada e notas (RN-005, RN-006)

```python
def validate_occurrence_fields(context_sentence, source_url, source_timestamp) -> OccurrenceFields:
    ctx = validate_optional_text(context_sentence, "context_sentence", CONTEXT_MAX)
    url = validate_url(source_url)
    ts  = resolve_timestamp(source_timestamp, url)
    return OccurrenceFields(ctx, url, ts)

def validate_capture(term, context_sentence=None, source_url=None, source_timestamp=None, notes=None) -> ValidatedCapture:
    original, display, normalized = validate_term_text(term)
    occ = validate_occurrence_fields(context_sentence, source_url, source_timestamp)
    n = validate_optional_text(notes, "notes", NOTES_MAX)
    return ValidatedCapture(original, display, normalized, occ.context_sentence, occ.source_url,
                            occ.source_timestamp_seconds, n)

def append_notes(current: str | None, new: str | None) -> str | None:
    if not new: return current
    combined = new if not current else f"{current}\n\n{new}"
    if len(combined) > NOTES_MAX: raise TermValidationError(NOTES_OVERFLOW, "notes", NOTES_MAX)
    return combined
```

A ordem de validação (termo → frase → URL → timestamp → notas) define qual erro aparece primeiro quando há vários; a API devolve um erro por vez.

### 6.6 Caso de uso `capture_term` (RF-001, RF-002, RN-004, RN-005, RN-006, RN-012)

```python
async def capture_term(db, clock, *, user_id, capture: ValidatedCapture) -> CaptureResult:
    now = clock.now()
    inserted_id = await db.scalar(
        pg_insert(Term).values(id=uuid7(), user_id=user_id, text=capture.display_text,
                               normalized_text=capture.normalized_text, notes=capture.notes,
                               status="pending", origin="manual", created_at=now, updated_at=now)
        .on_conflict_do_nothing(index_elements=["user_id", "normalized_text"])
        .returning(Term.id))
    if inserted_id is not None:
        term_id, text, created = inserted_id, capture.display_text, True
    else:
        term = await db.scalar(select(Term).where(Term.user_id == user_id,
                                                  Term.normalized_text == capture.normalized_text)
                               .with_for_update())
        term.notes = append_notes(term.notes, capture.notes)   # NOTES_OVERFLOW → rollback, nada salvo
        term_id, text, created = term.id, term.text, False      # texto exibido não muda (RN-003)
    occ = Occurrence(term_id=term_id, original_text=capture.original_text,
                     context_sentence=capture.context_sentence, source_url=capture.source_url,
                     source_timestamp_seconds=capture.source_timestamp_seconds, captured_at=now)
    db.add(occ); await db.flush()
    await db.commit()
    return CaptureResult(created=created, term=TermRef(term_id, text), occurrence_id=occ.id)
```

Em `NOTES_OVERFLOW` o caso de uso faz `await db.rollback()` antes de propagar o erro (nada é salvo). O endpoint apenas chama `validate_capture` com o corpo e repassa ao caso de uso.

### 6.7 Lote (RF-004, RF-005, RF-006, RN-007)

```python
def parse_bulk_text(text: str) -> list[BulkLine]:
    lines = text.splitlines()
    non_blank = [(i + 1, l) for i, l in enumerate(lines) if l.strip()]
    if len(non_blank) > BATCH_MAX_LINES: raise TermValidationError(BATCH_TOO_LARGE, "text", BATCH_MAX_LINES)
    out = []
    for number, line in non_blank:
        term_part, _, sentence_part = line.partition("|")       # divide no PRIMEIRO "|"
        term, sentence = term_part.strip(), (sentence_part.strip() or None)
        try:
            cap = validate_capture(term, context_sentence=sentence)
            out.append(BulkLine(number, term, sentence, cap, None))
        except TermValidationError as e:
            out.append(BulkLine(number, term, sentence, None, e))
    return out

def classify_batch(lines: list[BulkLine], existing_normalized: set[str]) -> list[ClassifiedLine]:
    seen: set[str] = set(); result = []
    for line in lines:
        if line.capture is None:
            result.append(ClassifiedLine(line, INVALID, False)); continue
        n = line.capture.normalized_text
        if n in seen:                    result.append(ClassifiedLine(line, EXISTING, True))
        elif n in existing_normalized:   result.append(ClassifiedLine(line, EXISTING, False))
        else:                            result.append(ClassifiedLine(line, NEW, False)); seen.add(n)
    return result
```

- `|`-só (`| frase`) → termo vazio → inválida (`term_required`). Frase acima de 1000 → inválida (`too_long`, `context_sentence`).
- **Prévia** (`preview_bulk_import`): `parse_bulk_text` → `SELECT normalized_text FROM terms WHERE user_id = :u AND normalized_text = ANY(:candidatos)` → `classify_batch` → totais por status. Sem escrita.
- **Confirmação** (`confirm_bulk_import`), numa única transação:
  1. `lines = parse_bulk_text(text)`; válidas = `[l for l in lines if l.capture]`; se vazio → `NO_VALID_LINES`.
  2. Primeiro texto exibido por normalizado (ordem das linhas): `firsts = {n: display}`.
  3. `INSERT INTO terms (...) VALUES (... para cada n em firsts, origin='bulk_import', status='pending', created_at=now) ON CONFLICT (user_id, normalized_text) DO NOTHING RETURNING id, normalized_text` → `created_set`.
  4. `SELECT id, normalized_text FROM terms WHERE user_id = :u AND normalized_text = ANY(:firsts)` → `id_by_normalized`.
  5. `INSERT` em massa de uma ocorrência por linha válida (`original_text`, `context_sentence`, `captured_at=now`).
  6. `commit`. Resumo: `terms_created = len(created_set)`; `occurrences_added = len(válidas) - terms_created`; `lines_ignored = número de linhas inválidas`.
  - Qualquer exceção → `rollback` e propagação (500). O lote não traz notas, então não há anexação.

### 6.8 Edição de termo (RF-011, RN-008)

```python
async def update_term(db, *, user_id, term_id, term_raw: str | None | Unset, notes_raw: str | None | Unset):
    term = await _get_owned_term(db, user_id, term_id)          # TermNotFound
    if term_raw is not UNSET:
        _, display, normalized = validate_term_text(term_raw)
        if normalized != term.normalized_text:
            other = await db.scalar(select(Term).where(Term.user_id == user_id,
                                    Term.normalized_text == normalized, Term.id != term.id))
            if other: raise TermConflict(TermRef(other.id, other.text))
        term.text, term.normalized_text = display, normalized   # só grafia diferente: permitido
    if notes_raw is not UNSET:
        term.notes = validate_optional_text(notes_raw, "notes", NOTES_MAX)   # substitui (não anexa)
    try: await db.commit()
    except IntegrityError as e:
        await db.rollback()
        if "uq_terms_user_id_normalized_text" in str(e.orig):  # corrida
            other = <busca pelo normalized>; raise TermConflict(TermRef(other.id, other.text))
        raise
    return await get_term(db, user_id=user_id, term_id=term_id)
```

### 6.9 Lista (RF-007–RF-009, RN-010)

```python
occ_stats = (select(Occurrence.term_id, func.count().label("cnt"), func.max(Occurrence.captured_at).label("last"))
             .group_by(Occurrence.term_id).subquery())
count = func.coalesce(occ_stats.c.cnt, 0)
last_seen = func.coalesce(occ_stats.c.last, Term.created_at)
base = select(Term.id, Term.text, Term.created_at, count, last_seen) \
       .outerjoin(occ_stats, occ_stats.c.term_id == Term.id).where(Term.user_id == user_id)

if q := (q or "").strip():
    pattern = "%" + escape_like(unify_quotes(q)) + "%"           # escapa \ % _ ; ESCAPE '\'
    def t(col): return func.translate(col, "’‘“”", "''\"\"")
    base = base.where(or_(t(Term.text).ilike(pattern, escape="\\"),
                          t(Term.notes).ilike(pattern, escape="\\"),
                          exists().where(Occurrence.term_id == Term.id,
                                         t(Occurrence.context_sentence).ilike(pattern, escape="\\"))))
order = {"recent":      [Term.created_at.desc()],
         "last_seen":   [last_seen.desc()],
         "alpha":       [func.lower(Term.text).asc()],
         "occurrences": [count.desc()]}[sort] + [Term.id.desc()]
total = await db.scalar(select(func.count()).select_from(base.subquery()))
rows = await db.execute(base.order_by(*order).limit(limit).offset(offset))
```

Um termo aparece uma vez mesmo que várias ocorrências casem (o filtro de ocorrência é `EXISTS`, não join).

### 6.10 Isolamento (RN-012)

Todo caso de uso que recebe `term_id` busca com `Term.id == term_id AND Term.user_id == user_id` (`_get_owned_term`, em `application/terms/`, compartilhado); ocorrência com `Occurrence.id == occurrence_id AND Occurrence.term_id == term_id` após validar o termo. Ausência → `TermNotFound`/`OccurrenceNotFound` (404), indistinguível de "não existe".

### 6.11 Backup (RF-015)

```bash
#!/usr/bin/env bash
set -Eeuo pipefail
source "${BACKUP_ENV_FILE:-/opt/vocab/backup.env}"
# lê POSTGRES_USER/POSTGRES_DB do APP_ENV_FILE (sem `source` do .env inteiro: só as duas chaves)
ping() { [ -n "${HC_PING_URL:-}" ] && curl -fsS -m 10 --retry 3 "${HC_PING_URL}$1" >/dev/null || true; }
tmp=$(mktemp -d "$WORK_DIR/backup.XXXXXX"); trap 'rm -rf "$tmp"' EXIT
trap 'ping /fail' ERR
umask 077; ping /start
dc() { IMAGE_TAG="$(cat /opt/vocab/current_tag)" docker compose --env-file "$APP_ENV_FILE" -f "$COMPOSE_FILE_PATH" "$@"; }
dc exec -T db pg_dump -U "$PG_USER" -Fc "$PG_DB" > "$tmp/db.dump"
[ -s "$tmp/db.dump" ]
dc exec -T db pg_restore --list < "$tmp/db.dump" > /dev/null   # dump legível
age -R "$AGE_RECIPIENTS_FILE" -o "$tmp/db.dump.age" "$tmp/db.dump"; rm "$tmp/db.dump"
day=$(date -u +%F)
rclone copyto "$tmp/db.dump.age" "$RCLONE_REMOTE/daily/$day.dump.age"
[ "$(date -u +%d)" = "01" ] && rclone copyto "$tmp/db.dump.age" "$RCLONE_REMOTE/monthly/$(date -u +%Y-%m).dump.age"
ping ""
```

(Pseudo-código: a implementação final deve passar no `shellcheck` e conferir a interpolação do compose com `IMAGE_TAG`.)

- **Retenção**: regras de lifecycle no bucket R2 `vocab-backups`: prefixo `daily/` → excluir após 14 dias; prefixo `monthly/` → excluir após 186 dias. O script não apaga nada.
- **Timer**: `vocab-backup.timer` com `OnCalendar=*-*-* 06:30:00 UTC` (03:30 em Brasília), `Persistent=true`, `RandomizedDelaySec=15min`; `vocab-backup.service` `Type=oneshot`, `User=deploy`, `Group=deploy`, `ExecStart=/opt/vocab/deploy/backup.sh`.
- **Alerta**: check no Healthchecks.io com período de 1 dia e tolerância de 2 h; notificação por e-mail. Falha explícita (`/fail`) ou ausência de ping disparam o alerta.

## 7. Tarefas de Implementação

Ordem: fases A → B → C, com a fase D (backup) podendo correr em paralelo a B/C. A tarefa T-018 (importação da lista real) só acontece depois de T-016 (backup validado em produção).

Em todas as tarefas: `just lint`, `just typecheck` e os testes relevantes passam; tarefas que mudam rotas/schemas terminam com `just gen-client`.

### 7.1 Lotes de desenvolvimento

As tarefas são implementadas em lotes, não uma a uma. Cada lote termina com `just lint`, `just typecheck` e `just test` verdes e um commit aprovado pelo usuário. A E1 inteira vai num único PR (`feat/F-01-term-capture`); os commits por lote são os pontos de revisão.

| Lote | Tarefas | Entrega | Motivo do agrupamento |
|---|---|---|---|
| 1 | T-001, T-002, T-003 | Domínio, modelos ORM e migração `0002` | Lógica pura e schema; testes unit e integration, sem API |
| 2 | T-004, T-005 | `POST /terms`, prévia e confirmação do lote, infraestrutura de erros | T-004 cria a base de erros e a fixture que a T-005 usa |
| 3 | T-006, T-007, T-008 | Lista, detalhe, edição e exclusão; `just gen-client` | Fecha o contrato da API antes do frontend |
| 4 | T-009, T-010, T-011 | Fundação do frontend, captura e lista | Primeira fatia usável no navegador |
| 5 | T-012, T-013 | Detalhe/edição e importação em lote | Completa as telas |
| 6 | T-014, T-015, T-017 | Scripts de backup e restore, documentação | Sem dependências; pode ser antecipado |
| — | T-016, T-018 | Operacional em produção | Só após o merge e o deploy (T-016 exige `deploy/backup.sh` publicado) |

### Fase A — Domínio e persistência

#### T-001 — Domínio: normalização e validação de campos

- **O que**: enums (`TermStatus`, `TermOrigin`, `TermType`), `TermErrorCode`, `TermValidationError`, constantes de limite, `collapse_ws`, `unify_quotes`, `display_text`, `normalize_term`, `validate_term_text`, `parse_timestamp`, `timestamp_from_youtube_url`, `resolve_timestamp`, `clean_optional`, `validate_url`, `validate_optional_text` (seções 6.1–6.4).
- **Onde**: `backend/app/domain/terms.py`, `backend/tests/unit/test_terms_domain.py`.
- **Dependências**: —
- **Critério de aceite**: todos os exemplos das seções 6.1–6.4 passam; RN-001, RN-002, RN-003, RN-011 e validações da seção 5 do FRD cobertas.
- **Testes**: unitários parametrizados — normalização (cada passo da RN-001, `to` sozinho, apóstrofos/aspas tipográficos, pontuação interna preservada, sem lematização); `display_text`; termo vazio/só espaços → `term_required`; 201 caracteres → `too_long`; `!!!` e `$` → `term_no_alnum`; timestamps válidos/inválidos (incluindo `1:75`, `1:60:00`, `abc`, `:30`); YouTube (`t=222`, `222s`, `3m42s`, `1h2m3s`, host não YouTube, `t` inválido, explícito prevalece); URL (`ftp://`, sem host, com espaço, 2049 caracteres, `HTTPS://` aceito).
- **Complexidade**: Média.

#### T-002 — Domínio: captura validada, notas e lote

- **O que**: `ValidatedCapture`, `OccurrenceFields`, `validate_occurrence_fields`, `validate_capture`, `append_notes`, `BulkLine`, `ClassifiedLine`, `LineStatus`, `parse_bulk_text`, `classify_batch` (seções 6.5 e 6.7).
- **Onde**: `backend/app/domain/terms.py`, `backend/tests/unit/test_terms_domain.py`.
- **Dependências**: T-001.
- **Critério de aceite**: RN-005, RN-006, RN-007 e RF-006 implementadas como funções puras; opcionais vazios viram `None`.
- **Testes**: unitários — `append_notes` (sem notas atuais, sem novas, anexa com linha em branco, estoura 2000 → `notes_overflow`); `parse_bulk_text` (linhas em branco ignoradas e fora da contagem, divisão no primeiro `|`, frase com `|` interno, `termo |` sem frase, `| frase` inválida, frase > 1000 inválida, 1000 linhas ok, 1001 → `batch_too_large`, numeração de linha considera as em branco); `classify_batch` (novo, existente no banco, repetido no lote marcado `duplicate_in_batch`, inválido).
- **Complexidade**: Média.

#### T-003 — Modelos ORM e migração `0002`

- **O que**: modelos `Term` e `Occurrence` (seção 2), exportados em `models/__init__.py`; migração `0002_terms.py` gerada por `just migration "terms and occurrences"`, renomeada/ajustada e revisada à mão (nomes de constraints, `server_default` de `status`, `ondelete="CASCADE"`, `CHECK`s).
- **Onde**: `backend/app/adapters/db/models/{term,occurrence,__init__}.py`, `backend/migrations/versions/0002_terms.py`, `backend/tests/integration/test_terms_schema.py`.
- **Dependências**: T-001 (enums usados nos `CHECK`).
- **Critério de aceite**: `just migrate` aplica; `downgrade` até `base` e `upgrade` até `head` funcionam (teste existente `test_migrations_downgrade_to_base_and_upgrade_to_head`); constraints garantem RN-002 no banco.
- **Testes**: integração — `uq_terms_user_id_normalized_text` rejeita duplicata do mesmo usuário e aceita o mesmo normalizado em usuários diferentes; `CHECK` de `status`, `origin`, `term_type`, `notes` > 2000 e timestamp negativo rejeitam valores inválidos; excluir termo remove ocorrências; excluir usuário remove termos; `status` default `pending`.
- **Complexidade**: Média.

### Fase B — Casos de uso e API

#### T-004 — Captura individual (`POST /terms`) e infraestrutura de erros

- **O que**: `application/terms/{dto,errors,capture}.py` (seção 6.6); `api/v1/errors.py` (handlers) registrado em `main.py`; `api/v1/schemas/terms.py` (`ErrorInfo`, `ErrorResponse`, `TermRef`, `CaptureRequest`, `CaptureResponse`); `api/v1/terms.py` com `POST /terms`; router incluído em `api/v1/router.py`; fixture `other_user` e helper de factory para testes; `just gen-client`.
- **Onde**: arquivos citados + `backend/tests/api/test_terms_capture.py`, `backend/tests/integration/test_terms_schema.py` (concorrência).
- **Dependências**: T-002, T-003.
- **Critério de aceite**: RF-001, RF-002, RN-003–RN-006, RN-012; mensagens/códigos da seção 7 do FRD para captura; duas capturas simultâneas resultam em um termo e duas ocorrências.
- **Testes**:
  - API: captura nova → 201 `created=true`, termo `pending`/`manual`, `term_type` nulo, 1 ocorrência com `original_text` sem espaços nas pontas e `captured_at` do `FakeClock`; recaptura com `Give Up!` e `to give up` → `created=false`, mesmo id, texto exibido inalterado, 2–3 ocorrências; recaptura sem contexto cria ocorrência; notas anexadas com linha em branco; `notes_overflow` → 422 e nada salvo (contagem de ocorrências inalterada); cada código de erro 422 com `field`/`max`; URL do YouTube preenche o timestamp; mesmo termo de outro usuário não é reaproveitado (cria termo próprio); sem sessão → 401; sem `Origin` → 403.
  - Integração: `test_concurrent_capture_creates_single_term` — duas `AsyncSession` independentes do `engine` (commits reais, fora da transação com rollback), `asyncio.gather` de duas `capture_term` do mesmo termo novo; espera 1 termo, 2 ocorrências, um `created=true` e um `false`; limpeza explícita do usuário criado no teste.
- **Complexidade**: Alta.

#### T-005 — Importação em lote (`POST /terms/bulk/preview` e `POST /terms/bulk`)

- **O que**: `application/terms/bulk_import.py` (seção 6.7); schemas `BulkRequest`, `BulkPreviewResponse`, `BulkLineResponse`, `BulkSummaryResponse`; rotas; `just gen-client`.
- **Onde**: `backend/app/application/terms/bulk_import.py`, `backend/app/api/v1/{terms.py,schemas/terms.py}`, `backend/tests/api/test_terms_bulk.py`.
- **Dependências**: T-004.
- **Critério de aceite**: RF-004, RF-005, RF-006, RN-007; prévia não grava; confirmação tudo ou nada; resumo coerente com a prévia.
- **Testes**: API — prévia classifica novo/existente/inválido com motivo e totais, e não grava nada (contagem antes/depois); linhas em branco ausentes; repetido no lote → 1 termo + N ocorrências, `duplicate_in_batch` na prévia; confirmação cria termos com `origin=bulk_import` e não altera `origin` de termos existentes; resumo == totais da prévia quando nada mudou; termo criado entre prévia e confirmação → resumo reflete o estado real (conta como ocorrência adicionada); 1001 linhas → 422 `batch_too_large` nas duas rotas; só linhas inválidas → 422 `no_valid_lines`; falha no meio (monkeypatch do insert de ocorrências para lançar) → nenhum termo salvo; isolamento: termo de outro usuário com o mesmo texto não é classificado como existente.
- **Complexidade**: Alta.

#### T-006 — Lista com busca, ordenação e paginação (`GET /terms`)

- **O que**: `application/terms/list_terms.py` (seção 6.9); schemas `TermListItemResponse`, `TermPageResponse`; rota com `Query` validados; `just gen-client`.
- **Onde**: `backend/app/application/terms/list_terms.py`, rota/schemas, `backend/tests/api/test_terms_list.py`.
- **Dependências**: T-003 (dados de teste via factory); T-004 para a factory/fixture compartilhada.
- **Critério de aceite**: RF-007, RF-008, RF-009, RN-010, RN-012.
- **Testes**: API — campos e `total`; paginação (`limit`/`offset`, última página); busca sem diferenciar maiúsculas por texto, notas e frase de contexto; termo com duas ocorrências que casam aparece uma vez; `%` e `_` na busca tratados literalmente; `don’t` encontra `don't` e vice-versa; cada ordenação (incluindo "visto por último" com termo sem ocorrências usando `created_at`, e desempate estável); busca combinada com ordenação; termos de outro usuário nunca aparecem; `sort` inválido e `limit` > 100 → 422.
- **Complexidade**: Média.

#### T-007 — Detalhe, edição e exclusão de termo

- **O que**: `application/terms/{get_term,update_term,delete_term}.py` e helper `_get_owned_term` (seções 6.8 e 6.10); schemas `TermDetailResponse`, `OccurrenceResponse`, `TermUpdateRequest`; rotas `GET`/`PATCH`/`DELETE /terms/{term_id}`; `just gen-client`.
- **Onde**: arquivos citados, `backend/tests/api/test_terms_detail.py`.
- **Dependências**: T-004.
- **Critério de aceite**: RF-010, RF-011, RF-012, RN-008, RN-012.
- **Testes**: API — detalhe com ocorrências em ordem decrescente de `captured_at`; termo sem ocorrências; editar texto recalcula normalizado; colisão → 409 com `existing_term`; `Give up` → `give up` no mesmo termo permitido; editar só notas, limpar notas (`null` e `""`); validações 422 (`term_required`, `too_long`); exclusão remove ocorrências; 404 para inexistente, já excluído e de outro usuário (GET, PATCH, DELETE).
- **Complexidade**: Média.

#### T-008 — Edição e exclusão de ocorrência

- **O que**: `application/terms/{update_occurrence,delete_occurrence}.py`; schema `OccurrenceUpdateRequest`; rotas `PUT`/`DELETE /terms/{term_id}/occurrences/{occurrence_id}`; `just gen-client`.
- **Onde**: arquivos citados, `backend/tests/api/test_occurrences.py`.
- **Dependências**: T-007.
- **Critério de aceite**: RF-013, RF-014, RN-009, RN-011, RN-012.
- **Testes**: API — edição dos três campos, limpeza (nulos), `original_text`/`captured_at` inalterados; RN-011 na edição (URL do YouTube sem timestamp explícito); 422 de URL/timestamp/tamanho; excluir a última ocorrência mantém o termo (detalhe com lista vazia); 404 para ocorrência de outro termo, termo de outro usuário e ocorrência inexistente.
- **Complexidade**: Baixa.

### Fase C — Frontend

#### T-009 — Fundação do frontend de termos

- **O que**: confirmar `schema.d.ts` atualizado (`just gen-client`); adicionar shadcn `textarea`, `alert-dialog`, `select`, `badge`; `error-messages.ts`, `format.ts`, `search-params.ts`; `ConfirmDialog.tsx`; `AppShell` com navegação e botão "+" (RF-003); handlers MSW padrão de `/api/v1/terms`.
- **Onde**: `frontend/src/features/terms/`, `frontend/src/components/ui/`, `frontend/src/components/layout/AppShell.tsx`, `frontend/src/test/handlers.ts`.
- **Dependências**: T-004–T-008 (contrato da API).
- **Critério de aceite**: RF-003 (botão visível em todas as telas autenticadas, exceto `/capture`); mensagens do FRD §7 mapeadas.
- **Testes**: unitários Vitest — `messageFor` para cada código (incluindo `too_long` com rótulo e `term_conflict`) e código desconhecido; `extractApiError`; `formatTimestamp` (0, 59, 222, 3600, 3725); `validateTermListSearch` (defaults, `sort` inválido); componente — `AppShell` renderiza o link "+" para `/capture`.
- **Complexidade**: Baixa.

#### T-010 — Tela de captura

- **O que**: rota `/capture`, `CaptureForm.tsx`, `useCaptureTerm.ts` (seção 4.3).
- **Onde**: `frontend/src/routes/_authenticated/capture.tsx`, `frontend/src/features/terms/`.
- **Dependências**: T-009.
- **Critério de aceite**: RF-001, RF-002, RF-003; formulário limpo e refocado após salvar; aviso com link para termo existente.
- **Testes**: componente (MSW) — envio com campos opcionais vazios vira `null`; sucesso `created=true` limpa e mostra "Termo salvo."; `created=false` mostra o aviso com ação para o detalhe; 422 com `field` mostra a mensagem no campo certo (`invalid_timestamp`, `invalid_url`, `notes_overflow`); botão desabilitado durante o envio.
- **Complexidade**: Média.

#### T-011 — Lista com busca e ordenação

- **O que**: `_authenticated/index.tsx` com `validateSearch`; `TermList.tsx`, `TermListToolbar.tsx`; `useInfiniteQuery` com "Carregar mais".
- **Onde**: `frontend/src/routes/_authenticated/index.tsx`, `frontend/src/features/terms/`.
- **Dependências**: T-009.
- **Critério de aceite**: RF-007, RF-008, RF-009; estados vazios do FRD §7.
- **Testes**: componente (MSW) — renderiza itens com contagem e data; "Carregar mais" busca com `offset` correto e some quando `total` é atingido; busca envia `q` após debounce; troca de ordenação envia `sort`; lista vazia sem busca mostra "Você ainda não tem termos." com atalhos; busca sem resultado mostra "Nenhum termo encontrado.".
- **Complexidade**: Média.

#### T-012 — Detalhe, edição e exclusão

- **O que**: rota `/terms/$termId`; `TermDetail.tsx`, `TermEditForm.tsx`, `OccurrenceItem.tsx`, `OccurrenceEditForm.tsx`; hooks de mutation com invalidação.
- **Onde**: `frontend/src/routes/_authenticated/terms/$termId.tsx`, `frontend/src/features/terms/`.
- **Dependências**: T-009.
- **Critério de aceite**: RF-010–RF-014, RN-008 na interface; confirmações com os textos do FRD.
- **Testes**: componente (MSW) — exibe ocorrências com link da fonte e timestamp formatado; editar termo com 409 mostra "Já existe o termo *Y*." com link; exclusão do termo pede confirmação com nome e contagem e navega para a lista; editar ocorrência envia os três campos; excluir ocorrência pede confirmação; 404 mostra "Termo não encontrado.".
- **Complexidade**: Média.

#### T-013 — Tela de importação em lote

- **O que**: rota `/import`, `BulkImport.tsx` (seção 4.3).
- **Onde**: `frontend/src/routes/_authenticated/import.tsx`, `frontend/src/features/terms/BulkImport.tsx`.
- **Dependências**: T-009.
- **Critério de aceite**: RF-004, RF-005, RF-006; mensagens do FRD para lote grande, sem linhas válidas e falha.
- **Testes**: componente (MSW) — prévia mostra badges, motivo e totais; editar o texto descarta a prévia; "Importar" desabilitado sem linhas válidas; confirmação mostra o resumo; 422 `batch_too_large` mostra a mensagem; 500 mostra "Não foi possível importar. Nenhum termo foi salvo; tente novamente.".
- **Complexidade**: Média.

### Fase D — Backup, documentação e entrada em produção

#### T-014 — Script de backup e units systemd

- **O que**: `deploy/backup.sh` (seção 6.11), `deploy/backup.env.example`, `deploy/systemd/vocab-backup.service` e `.timer`. Conferir na documentação atual do rclone a configuração do provider Cloudflare (S3 com `provider = Cloudflare`, `endpoint = https://<account_id>.r2.cloudflarestorage.com`, `no_check_bucket = true` para token restrito ao bucket) e se o `pg_dump` via socket local do container dispensa senha.
- **Onde**: `deploy/`.
- **Dependências**: — (pode correr em paralelo às fases B/C).
- **Critério de aceite**: RF-015 (parte do script); `shellcheck` sem avisos; execução local bem-sucedida contra o Postgres do `compose.yaml` de dev com `RCLONE_REMOTE` apontando para um diretório local e `HC_PING_URL` vazio; falha simulada (ex.: `AGE_RECIPIENTS_FILE` inexistente) sai com código ≠ 0 e não deixa dump em claro.
- **Testes**: verificação manual documentada (sem teste automatizado: script de infraestrutura no host).
- **Complexidade**: Média.

#### T-015 — Restore de teste e runbook

- **O que**: `deploy/restore-test.sh`; seção 6 do `deploy/README.md`: instalação de `age` e `rclone` no host; geração do par `age` na máquina local (chave privada fora do VPS, guardada no gerenciador de senhas); bucket R2 `vocab-backups` + token "Object Read & Write" restrito ao bucket; regras de lifecycle (`daily/` 14 dias, `monthly/` 186 dias); `rclone.conf` em `~deploy/.config/rclone/` (`chmod 600`); `/opt/vocab/backup.env` (`chmod 600`); check no Healthchecks.io; instalação das units como root (`install -m 644` em `/etc/systemd/system/`, `systemctl daemon-reload`, `enable --now vocab-backup.timer`; repetir após mudanças nas units); execução manual (`systemctl start vocab-backup.service`, `journalctl -u vocab-backup`); restore de teste (`restore-test.sh`) e restore real em produção (`pg_restore --clean --if-exists`, com a `api` parada); atualização do layout do VPS e da tabela de volumes.
- **Onde**: `deploy/restore-test.sh`, `deploy/README.md`.
- **Dependências**: T-014.
- **Critério de aceite**: `restore-test.sh` restaura localmente um backup gerado em T-014 e imprime contagens coerentes; runbook permite configurar tudo do zero.
- **Testes**: verificação manual (backup local de T-014 → restore-test).
- **Complexidade**: Média.

#### T-016 — Configuração do backup em produção e restore de teste (operacional)

- **O que**: após o deploy da E1 (ou só de `deploy/`), seguir o runbook no VPS: R2, chaves, `backup.env`, timer, Healthchecks.io; executar o backup manualmente; testar o alerta (ex.: pausar o check/forçar `/fail` com um `backup.env` inválido); baixar o dump e rodar `restore-test.sh` localmente; registrar o timer no guia da VPS (apenas o estado da máquina).
- **Onde**: VPS, Cloudflare, Healthchecks.io (executado pelo usuário, com apoio).
- **Dependências**: T-015 e deploy contendo `deploy/backup.sh`.
- **Critério de aceite**: critério de aceite 6 do FRD — objeto `daily/<data>.dump.age` no R2, alerta recebido numa falha, restore de teste funcionando.
- **Testes**: o próprio restore de teste.
- **Complexidade**: Média.

#### T-017 — Atualização da documentação

- **O que**: ADR 0002 (R2 escolhido, retenção por lifecycle, restore-test); spec §11.5 (`backup.sh`, `restore-test.sh`, `systemd/`, `/opt/vocab/backup.env`, `/opt/vocab/backup/`) e §11.7 (R2, lifecycle); FRD §11 (questão resolvida); overview §9.2 (`normalized_text` remete à regra de normalização do FRD, RN-001).
- **Onde**: `docs/`.
- **Dependências**: T-014, T-015 (conteúdo final do backup).
- **Critério de aceite**: nenhum documento cita "B2 ou R2" como pendente; layout do VPS na spec bate com o runbook.
- **Testes**: —
- **Complexidade**: Baixa.

#### T-018 — Validação em produção e importação da lista real (operacional)

- **O que**: após o merge (deploy automático) e T-016: capturar termos pelo celular (com frase de contexto) e conferir no log de acesso da `api` a duração de `POST /api/v1/terms` (< 300 ms); recapturar variações (`Give Up!`, `to give up`); importar a lista real via prévia → confirmação; conferir que o resumo bate com a prévia; validar busca e ordenações.
- **Onde**: produção.
- **Dependências**: T-010–T-013, T-016.
- **Critério de aceite**: critérios 1–5 do FRD em produção.
- **Testes**: verificação manual.
- **Complexidade**: Baixa.

### Grafo de dependências

```
T-001 → T-002 ─┐
T-001 → T-003 ─┴→ T-004 → T-005
                  T-004 → T-006
                  T-004 → T-007 → T-008
          {T-004..T-008} → T-009 → T-010, T-011, T-012, T-013
T-014 → T-015 → T-016 ──┐
T-014, T-015 → T-017    │
{T-010..T-013}, T-016 → T-018
```

## 8. Matriz de Rastreabilidade

### 8.1 Requisitos → tarefas

| Requisito | Tarefas |
|---|---|
| RF-001 Capturar termo | T-001, T-002, T-004, T-010 |
| RF-002 Capturar termo existente | T-002, T-004, T-010 |
| RF-003 Acesso rápido à captura | T-009, T-010 |
| RF-004 Prévia da importação | T-002, T-005, T-013 |
| RF-005 Confirmar importação | T-005, T-013 |
| RF-006 Repetido no mesmo lote | T-002, T-005, T-013 |
| RF-007 Listar termos | T-006, T-011 |
| RF-008 Buscar | T-006, T-011 |
| RF-009 Ordenar | T-006, T-011 |
| RF-010 Ver detalhe | T-007, T-012 |
| RF-011 Editar termo | T-007, T-012 |
| RF-012 Excluir termo | T-003 (cascade), T-007, T-012 |
| RF-013 Editar ocorrência | T-008, T-012 |
| RF-014 Excluir ocorrência | T-008, T-012 |
| RF-015 Backup diário externo | T-014, T-015, T-016, T-017 |
| RN-001 Normalização | T-001 |
| RN-002 Unicidade | T-001, T-003, T-004 |
| RN-003 Texto exibido | T-001, T-004, T-007 |
| RN-004 Estado e origem | T-003, T-004, T-005 |
| RN-005 Toda captura gera ocorrência | T-002, T-004, T-005 |
| RN-006 Anexar notas | T-002, T-004 |
| RN-007 Formato da linha do lote | T-002, T-005 |
| RN-008 Colisão na edição | T-007, T-012 |
| RN-009 Termo sem ocorrências | T-008, T-006 (visto por último) |
| RN-010 "Visto por último" | T-006 |
| RN-011 Timestamp da URL | T-001, T-004, T-008 |
| RN-012 Isolamento por usuário | T-003, T-004–T-008 |
| Critério de aceite 1 (captura rápida, < 300 ms) | T-004, T-010, T-018 |
| Critério de aceite 2 (sem duplicata) | T-001, T-004, T-018 |
| Critério de aceite 3 (importação) | T-005, T-013, T-018 |
| Critério de aceite 4 (busca e ordenação) | T-006, T-011, T-018 |
| Critério de aceite 5 (edição/exclusão) | T-007, T-008, T-012, T-018 |
| Critério de aceite 6 (backup e restore antes da lista real) | T-016 (gate de T-018) |

### 8.2 Edge cases → tratamento

| Cenário (FRD §7) | Tratamento | Tarefas |
|---|---|---|
| Termo vazio ou só com espaços | `term_required` (422) → "Informe o termo." | T-001, T-004, T-010 |
| Termo que normaliza para vazio (`!!!`) | `term_no_alnum` (422) | T-001, T-004, T-010 |
| Campo acima do limite | `too_long` + `field`/`max` (422) | T-001, T-002, T-004, T-007, T-008, T-010 |
| URL sem `http`/`https` ou malformada | `invalid_url` (422) | T-001, T-004, T-008 |
| Timestamp inválido (`1:75`, `abc`) | `invalid_timestamp` (422) | T-001, T-004, T-008 |
| Notas anexadas excederiam 2000 | `notes_overflow` (422), rollback | T-002, T-004, T-010 |
| Captura de termo existente | `created=false` + aviso com link | T-004, T-010 |
| Duas capturas simultâneas do mesmo termo | `ON CONFLICT DO NOTHING` + `FOR UPDATE`; teste de integração | T-004 |
| Lote com mais de 1000 linhas | `batch_too_large` (422) | T-002, T-005, T-013 |
| Lote sem nenhuma linha válida | `no_valid_lines` (422); botão desabilitado | T-005, T-013 |
| Linha do lote inválida | `status=invalid` + `error` por linha; ignorada | T-002, T-005, T-013 |
| Dados mudaram entre prévia e confirmação | Confirmação reaplica regras; resumo do que foi inserido | T-005 |
| Falha no meio da confirmação | Transação única, rollback; mensagem do FRD | T-005, T-013 |
| Edição de texto que colide | `term_conflict` (409) + link | T-007, T-012 |
| Termo/ocorrência inexistente ou excluído | 404 `term_not_found`/`occurrence_not_found` | T-007, T-008, T-012 |
| Busca sem resultados | "Nenhum termo encontrado." | T-011 |
| Lista vazia | "Você ainda não tem termos." + atalhos | T-011 |
| Sessão expirada durante a captura | Comportamento da E0 (`errorMiddleware` → redirect ao login); nada novo | — (coberto pela E0) |

## 9. Riscos e Pontos de Atenção

- **Backup é gate de dados reais**: a lista real só é importada após T-016. O deploy das telas pode acontecer antes; basta não importar.
- **Teste de concorrência**: o fixture `db_session` usa uma conexão única com rollback, que não reproduz concorrência. O teste de T-004 usa sessões próprias com commit real e precisa limpar os dados no final para não afetar outros testes.
- **`openapi-react-query` e infinite query**: confirmar na versão instalada (`^0.5`) a assinatura de `useInfiniteQuery` (`pageParamName`) e o formato das query keys para a invalidação.
- **shadcn com Base UI**: os componentes gerados usam `@base-ui/react`, não Radix; a API de `AlertDialog`/`Select` difere de exemplos antigos. Usar a documentação atual do shadcn.
- **rclone + R2**: token restrito a um bucket não pode criar/listar buckets; `no_check_bucket = true` evita erro no upload. Confirmar na documentação atual. A versão do `rclone` do apt precisa suportar o provider Cloudflare.
- **`docker compose exec` no backup**: o `compose.prod.yaml` interpola `IMAGE_TAG`; o script precisa defini-lo (a partir de `current_tag`) ou o compose pode falhar/avisar. Validar no VPS.
- **Units systemd** são copiadas para `/etc/systemd/system/` pelo root; mudanças no repositório não se aplicam sozinhas no deploy. O runbook deve dizer isso.
- **Mensagens de erro em dois lugares**: o código vem do backend e o texto vive no frontend (`error-messages.ts`). Um código novo no backend sem mapeamento cai na mensagem genérica; os tipos gerados (`ErrorCode` literal) ajudam a detectar.
- **Collation e ordenação alfabética**: `lower(text)` depende da collation do banco (imagem alpine). Para termos em inglês, o resultado é adequado; se surgir estranheza, avaliar `COLLATE "C"` ou ICU.
- **Desempenho da busca**: `ILIKE` com `translate` e `EXISTS` faz varredura sequencial; adequado para o volume previsto (~1000 termos). Revisitar (pg_trgm) só se ficar lento.

## 10. Fora do Escopo Técnico

| Item | Motivo |
|---|---|
| Testes E2E com Playwright | Decisão do usuário: adiados para uma entrega posterior |
| Tags (F-13 completo) | Fora do escopo do FRD (decisão confirmada) |
| Colunas `cefr_level`, `frequency_rank`, `source_title` | Sem uso na E1; entram nas entregas que as usam |
| Exibição de `status`/`term_type` e transições de estado | E2 |
| Lematização (`gave up` × `give up`) | E2 |
| Filtros por estado, tipo, CEFR, fonte; agrupamento por fonte | Fora do escopo do FRD |
| Adicionar ocorrência pela página de detalhe; mesclar termos | Fora do escopo do FRD |
| Separadores além de `\|` no lote; fonte comum a um lote | Fora do escopo do FRD |
| Paginação por cursor; índice trigram | Desnecessários para o volume previsto |
| Validação/normalização replicada no cliente | O servidor é a fonte da verdade; o cliente só usa `required`/`maxLength` |
| Web Share Target, extensão, exportação (F-14), offline | Fora do escopo do FRD |
