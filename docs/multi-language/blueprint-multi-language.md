# Blueprint Técnico — Vários idiomas de estudo (F-21)

> Funcionalidade **F-21** (vários idiomas de estudo, coreano primeiro). Documento autocontido; derivado do [FRD](frd-multi-language.md), resumido na seção 1.6. Decisões fechadas com o usuário em 2026-12-10.

## 1. Contexto

### 1.1 O que a funcionalidade resolve

Até a E5 o app supõe um falante de português aprendendo inglês. A F-21 transforma o idioma estudado num **curso**: cada termo pertence a um idioma, o usuário escolhe o **idioma ativo** num seletor no topo (guardado no servidor, vale em todos os aparelhos) e o app inteiro (lista, revisão, prática, contadores, configurações do idioma) mostra só aquele idioma. O primeiro idioma novo é o **coreano**, para uma segunda usuária iniciante, que dará feedback. Incluir outro idioma depois exige só código e configuração (prompt, voz, campos específicos), sem mudar o modelo nem as telas além dos rótulos e dos campos específicos.

O idioma nativo continua fixo em pt-BR. Telas com os componentes atuais, sem polimento visual (repaginação adiada).

### 1.2 Decisões tomadas no blueprint

| Decisão | Escolha | Motivo |
|---|---|---|
| Idiomas do perfil e idioma ativo | Tabela nova **`user_languages`** (PK `user_id, language`) com nível CEFR, novos/dia, revisões/dia e `active`; índice único parcial `(user_id) WHERE active` | Configurações por idioma (RN-003) ficam numa linha por idioma; "no máximo um ativo" garantido pelo banco, "pelo menos um" pela migração e pela CLI (RN-005). Sem FK circular entre `users` e a tabela |
| Idioma do termo e da rodada | Colunas `terms.language` e `practice_rounds.language`; cartões, registros de revisão e ocorrências herdam do termo por join | O termo não muda de idioma (RN-001); a rodada precisa de coluna própria porque `practice_round_terms.term_id` pode ficar nulo |
| Campos específicos | Ficam no `payload` JSONB, com chaves por idioma: inglês `ipa_us`, `inflections`; coreano `romanization`, `conjugations`, `speech_level` | **O IPA e as flexões existentes não precisam de migração**: já são as chaves do inglês. A API expõe um `pronunciation` genérico e os campos de cada idioma |
| Definições | `senses[].definition_en` vira **`definition`** (no idioma estudado) por migração de dados, e cada sentido ganha **`definition_pt`** (nula nos termos antigos). A definição exibida é calculada no backend (`display_definition`, RN-007) | Nome correto para qualquer idioma; regra de negócio fora do frontend |
| Forma usada na frase | Coluna `example_sentences.used_form` (nula nas frases antigas); validação "aparece literalmente na frase" e marcação da frente do cartão (RN-008) | A validação por flexões da E2 não funciona no coreano |
| Migrações | **Três**, cada uma na sessão em que o código passa a depender dela: `0007_languages` (só acrescenta, copia os dados atuais para o inglês), `0008_language_settings` (remove `cefr_level`, `new_cards_per_day` e `reviews_per_day` de `user_settings`), `0009_language_payload` (renomeia a definição no JSONB e tira o padrão `'en'` das colunas de idioma) | Cada sessão termina verde. **Não compatível com a versão anterior** (escolhido pelo usuário, opção A): rollback desta entrega = `alembic downgrade 0006` e depois a imagem anterior; o downgrade apaga os dados do coreano |
| Voz por idioma | `TTSProvider.synthesize(text, voice)`; o `languageCode` vem do nome da voz (`ko-KR-Chirp3-HD-…` → `ko-KR`). Variáveis **`TTS_VOICE_EN`** (`en-US-Chirp3-HD-Achird`) e **`TTS_VOICE_KO`** (`ko-KR-Chirp3-HD-Achernar`); saem `TTS_VOICE` e `TTS_LANGUAGE_CODE` | Voz coreana escolhida pelo usuário ouvindo amostras das 30 vozes (§1.3). A identidade do áudio já inclui a voz, então a separação por idioma sai sem coluna nova |
| Voz não configurada | `TTS_VOICE_KO=` vazio: os textos do coreano não são enfileirados e o lookup devolve "falhou" sem clip (sem "Gerar de novo"); a fila do inglês segue | Edge case do FRD ("o restante funciona"). Um nome de voz **inválido** continua como erro de configuração da E4 (pausa a fila de áudio): é erro do operador, registrado no log |
| Bandeiras | Biblioteca **`country-flag-icons`** (MIT, 1.6.20), import por bandeira (`country-flag-icons/react/3x2/US`, `.../KR`) | Só as duas bandeiras entram no bundle; desenhar a bandeira da Coreia à mão não compensa |
| Envio com teclado coreano (IME) | Função `preventImeEnter` no `onKeyDown` de todo `<form>`: bloqueia o Enter quando `nativeEvent.isComposing` ou `keyCode === 229`; contadores de caracteres com `normalize("NFC")`; validação final no celular Android (checagem manual) | O Chrome do Android manda `keyCode` 229 durante a composição, e o Safari dispara `compositionend` antes do Enter que confirma a sílaba (§1.3) |
| Idioma da rodada da prática | O idioma dos termos enviados (todos do mesmo idioma, senão 422) | Coerente mesmo se o idioma ativo mudar em outro aparelho entre o sorteio e o envio |
| Ações sobre um item | Nota, desfazer, suspensão, edição e enriquecimento usam o idioma **do item**, não o ativo | Edge case "idioma trocado em outro aparelho" |
| Listas, captura e contadores | Usam o idioma ativo **no servidor** no momento da requisição (`ActiveLanguageDep`) | RF-003, edge case "captura logo depois de trocar em outro aparelho" |
| Verso do cartão no coreano | Romanização e nível de fala; conjugações só no detalhe do termo (revisto no feedback: formas do presente também no verso, §11) | Escolhido pelo usuário; mesma regra do inglês (IPA no verso, flexões só no detalhe) |
| Prompts | Enriquecimento `enrich_term_v3.md` (base) + `enrich_term_v3.en.md` / `enrich_term_v3.ko.md`; avaliação `evaluate_sentence_v2.md` + `evaluate_sentence_v2.en.md` / `.ko.md`. Versão gravada: `enrich_term.v3.en`, `enrich_term.v3.ko` | Idioma novo = um arquivo de seção (RN-013); base comum sem duplicação |
| Termo sem Hangul no coreano | Validação local: termo coreano cujo texto não tem nenhum caractere Hangul e volta `recognized: true` é resposta inválida (vai para a correção) | Impede que a IA "corrija" `apple` para `사과` (tradução no lugar de correção); o caminho certo é `unrecognized` (RF-013) |
| Nível do usuário criado pela CLI | Inglês com os padrões da RN-004 (`A1`, 10, 100) | RN-005; hoje o padrão sem linha é `B1`, que só vale para a migração dos usuários existentes |
| ADRs | **ADR 0019** (idioma como curso) e atualização dos ADRs 0015 (prompt por idioma) e 0017 (voz por idioma) | A visão muda de "aprender inglês" para "aprender idiomas, inglês primeiro" |

### 1.3 Fatos verificados (2026-12-10)

- **Vozes coreanas**: `GET https://texttospeech.googleapis.com/v1/voices?languageCode=ko-KR` lista **30 vozes Chirp 3 HD** (`ko-KR-Chirp3-HD-<nome>`, os mesmos nomes do inglês: Achernar, Achird, Aoede, Charon, Kore…). Amostras das 30 geradas com "먹다. 어제 친구랑 같이 학교 앞에서 떡볶이를 먹었어요. 정말 맛있었어요!" (1.230 caracteres); o usuário escolheu **`ko-KR-Chirp3-HD-Achernar`** (feminina).
- **Franquia**: a [tabela de preços](https://cloud.google.com/text-to-speech/pricing) cobra o Chirp 3 HD por SKU (1M de caracteres/mês grátis, depois US$ 30/1M), sem distinção de idioma. A trava mensal atual (`month_characters`, soma de `provider_call_logs.input_characters`) já soma todos os idiomas: nada muda.
- **Requisição**: `POST v1/text:synthesize` com `{"voice": {"languageCode": "ko-KR", "name": "ko-KR-Chirp3-HD-Achernar"}}`; mesmo corpo e resposta do inglês.
- **IME no Safari**: o [WebKit 165004](https://bugs.webkit.org/show_bug.cgi?id=165004) registra que o Safari envia o Enter que confirma a composição com `isComposing === false`, depois do `compositionend`; o [guia do Chrome](https://developer.chrome.com/docs/modern-web-guidance/guides/forms/ime-safe-enter-submit) recomenda checar `isComposing` **e** `keyCode === 229`. Não há fonte confirmando o comportamento atual dos teclados coreanos no celular: por isso a checagem manual (critério 7). **Correção (2026-12-10):** os usuários usam Android, não iPhone; a checagem é no Chrome e na PWA do Android, com o Gboard ou o teclado Samsung.
- **Bandeiras**: `country-flag-icons` 1.6.20, MIT, componentes React em `country-flag-icons/react/3x2` (import por bandeira: `import US from 'country-flag-icons/react/3x2/US'`).

### 1.4 Arquitetura relevante (estado após a E5)

- **Backend em camadas**: `domain/` puro; `application/` com casos de uso usando `AsyncSession` direto; `ports/` (`Clock`, `LLMProvider`, `TTSProvider`, `AudioStorage`, `Scheduler`); `adapters/` (`llm/gemini.py`, `tts/google_cloud.py` → `GoogleCloudTTS(credentials_file, voice, language_code, timeout_seconds)`, `storage/filesystem.py`); `api/v1/` (erros em `errors.py` com `_SIMPLE_ERRORS`; `ErrorCode` é um `Literal` em `schemas/terms.py`); composition root em `core/container.py`, wrappers em `api/deps.py` (`DbSession`, `CurrentUser`, `ClockDep`, `AudioConfigDep`, ...).
- **Termos (E1)**: `terms` com `UniqueConstraint("user_id", "normalized_text")` (nome `uq_terms_user_id_normalized_text`, citado em `application/terms/update_term.py` e `application/enrichment/process.py`); `capture.py` e `bulk_import.py` usam `on_conflict_do_nothing(index_elements=["user_id", "normalized_text"])`; `domain/terms.py` (`normalize_term`, `display_text`, `validate_term_text`, `validate_capture`...); `application/terms/{list_terms,get_term,update_term,ownership}.py`.
- **Enriquecimento (E2)**: `domain/enrichment.py` (`Sense{part_of_speech, definition_en, translation_pt, is_common}`, `GeneratedSentence{text, translation_pt, sense}`, `EnrichmentResult` com `ipa_us`, `inflections` e o validador que converte "não reconhecido com `canonical_form`" em correção; `validate_result(raw, request)`, `_check_sentences` exige o termo ou uma flexão; `to_payload`; `apply_enrichment_patch` com `SensePatch{index, definition_en, translation_pt}` e `ipa`; `validate_settings(cefr_level, interests, daily_cost_limit_usd)`); prompt `application/enrichment/prompt.py` + `prompts/enrich_term_v2.md` (`PROMPT_VERSION = "enrich_term.v2"`); `process.py` (`claim_next` monta o prompt com o `cefr_level` de `get_settings`; `run_processing`; `apply_result`; `_find_colliding` por `user_id` + `normalized_text`; `_replace_ai_sentences`); `merge.py`, `edit.py`, `reprocess.py`; `settings.py` (`get_settings`, `update_settings` com upsert em `user_settings`), `settings_view.py`.
- **Revisão (E3)**: `cards` (`user_id`, `term_id`, ...; sem idioma); `application/review/session.py` (`get_session(db, scheduler, now, *, user_id, voice, extend)`, `_candidates`, `day_counters(db, user_id, now)` sobre `review_logs`, `load_card_content` com `ai_forms = canonical + inflections + texto`, `build_card_view` com `TermRefView(id, text, ipa, audio)`, `_senses` lendo `definition_en`); `settings.py` (`get_review_settings`); `domain/review.py` (`ReviewSettings`, `validate_review_settings` com os 5 campos, `select_front(cursor, occurrences, ai_sentences, ai_forms)`, `find_highlight`, `plan_session`).
- **Áudio (E4)**: `audio_clips` único por `(user_id, voice, text_hash)`; `AudioConfig(voice, ...)`; `reconcile.py` (`_desired_texts` = termo, frases e contextos dos termos com enriquecimento + `suggested_text` das tentativas; clip com voz diferente da configurada é removido); `lookup.py` (`audio_refs(db, *, user_id, voice, texts)`); `process.py` (`claim_next_audio`, `run_synthesis` chama `tts.synthesize(text)`; erro de configuração pausa a fila); `practice/suggestion_audio.py`. A voz (`audio_config.voice`) é repassada por ~20 funções.
- **Prática (E5)**: `practice_rounds` (`user_id`, `created_at`, índice `(user_id, created_at)`), `practice_round_terms`, `practice_attempts`; `application/practice/{draw,submit,evaluate,prompt,history,suggestion_audio}.py`; prompt `prompts/evaluate_sentence_v1.md`; `draw.py` (`eligible_candidates`, `recent_term_ids`, `senses_from_payload` lendo `definition_en`).
- **CLI**: `app/cli/__main__.py` (`create-user`, `seed-dev`, `reenrich-legacy`); `application/auth/create_user.py`.
- **Frontend**: `components/layout/AppShell.tsx` (cabeçalho com marca, navegação Revisar · N/Praticar/Termos/Importar, configurações e Sair; botão flutuante de captura); `features/terms/{CaptureForm,BulkImport,TermList,TermListToolbar,TermDetail,TermEditForm,OccurrenceItem,OccurrenceEditForm,error-messages}.tsx|ts`; `features/enrichment/{EnrichmentView,EnrichmentEditForm,EnrichmentNotices,SentenceForm,labels}.tsx|ts`; `features/review/{CardBack,CardFront,ReviewHome,useReviewHotkeys}.tsx|ts`; `features/practice/{AttemptForm,DrawnTerms,...}`; `features/settings/{SettingsForm,review-settings}.tsx|ts`; `features/auth/LoginForm.tsx`; `$api` e `meQueryOptions` em `src/api/client.ts`; MSW em `src/test/handlers.ts`; dados de teste em `features/*/test-data.ts`.

### 1.5 Stack e convenções

| Item | Valor |
|---|---|
| Backend | Python 3.14, uv, FastAPI, Pydantic v2, SQLAlchemy 2.0 async, psycopg 3, Alembic, structlog, httpx, google-genai, google-auth |
| Frontend | Node 26, pnpm, React 19, TS strict, Vite, TanStack Router/Query, openapi-fetch + openapi-react-query, Tailwind v4, shadcn/ui (base-ui), lucide-react |
| Banco | PostgreSQL 18 |
| Testes backend | `unit` (sem banco), `integration` (Postgres via testcontainers), `api` (`httpx.AsyncClient`; fixtures `client`, `auth_client`, `user`, `other_user`, `fake_clock`, `db_session`); fakes `FakeLLMProvider(script=[...])`, `FakeTTSProvider`, `InMemoryAudioStorage`, `FakeClock`; `tests/factories.py` |
| Testes frontend | Vitest + Testing Library + MSW (`openapi-msw`) |
| Comandos | `just lint`, `just typecheck`, `just test`, `just gen-client`, `just migrate`, `just dev` |

Convenções: código, nomes, endpoints e commits em inglês; documentação e interface em pt-BR; JSON em `snake_case`; tabelas no plural; regras em `domain/`/`application/`, nunca nos routers; provedores externos só via port, com fake; tempo via `Clock`; comentários só para o *porquê*; arquivos gerados (`schema.d.ts`, `routeTree.gen.ts`) não são editados à mão; **nenhuma API paga em testes**; `just gen-client` após mudar rotas ou schemas; segredos só em `/run/secrets`; `.env.example` atualizado; **nenhum texto do usuário nos logs** (só ids, tamanhos e códigos).

### 1.6 Requisitos do FRD (resumo)

**Conceitos.** *Idioma suportado*: que o app sabe enriquecer, falar e avaliar (`en`, `ko`). *Idioma em estudo*: suportado e adicionado ao perfil. *Idioma ativo*: o em estudo selecionado; sempre exatamente um. *Base comum*: campos que todo idioma tem (§2.4). *Campos específicos*: só de um idioma. *Forma usada na frase*: o trecho exato da frase de exemplo em que o termo aparece, já flexionado (`먹었어요` para `먹다`).

| ID | Resumo |
|---|---|
| RF-001 | Topo de todas as telas autenticadas: bandeira e nome do idioma ativo; ao tocar, lista dos idiomas em estudo com bandeira, nome e cartões de hoje (RN-011); escolher torna ativo |
| RF-002 | "Estudar outro idioma" no fim da lista: idiomas suportados fora do perfil; escolhe o nível CEFR (padrão `A1`); entra com os padrões (RN-004) e vira ativo; some se todos já estão no perfil |
| RF-003 | Trocar vale na hora e em todos os aparelhos (servidor); tela recarrega com os dados do novo idioma; tela de item de outro idioma volta para a lista de termos |
| RF-004 | Bandeira vetorial (não emoji): EUA para o inglês, Coreia do Sul para o coreano |
| RF-005 | Tudo recortado pelo idioma ativo: lista, busca, filtros, detalhe, propostas de fusão, revisão e contadores, prática (sorteio e histórico), tela inicial |
| RF-006 | Captura (individual e lote) no idioma ativo no momento da captura |
| RF-007 | Configurações: seção do idioma ativo (nome no título) com nível CEFR, novos/dia, revisões/dia; o resto continua global |
| RF-008 | Enriquecimento usa instruções, campos e nível **do idioma do termo** |
| RF-009 | Duas definições por sentido; exibe a pt-BR em `A1`/`A2` e a do idioma do `B1` em diante (RN-007) |
| RF-010 | Detalhe e verso mostram os campos específicos do idioma no lugar do IPA/flexões; rótulos por idioma ("Pronúncia (IPA)", "Romanização") |
| RF-011 | Romanização só no verso e no detalhe, nunca na frente |
| RF-012 | Edição cobre as duas definições e o campo de pronúncia do idioma, com os limites da §2.4 |
| RF-013 | Texto que não é do idioma do termo → `unrecognized`; mensagem "Não reconhecemos *X* como um termo em coreano. Se ele for de outro idioma, troque o idioma ativo e capture de novo; depois exclua este termo." |
| RF-014 | Todo áudio (termo, frases de exemplo, contexto, próprias, versão sugerida) com a voz do idioma do termo ou da rodada; voz fixa por idioma, definida pelo operador |
| RF-015 | Prática sorteia, pede e avalia no idioma ativo; feedback em pt-BR; a rodada pertence ao idioma em que foi criada |
| RF-016 | Migração: todo usuário existente tem o inglês como único idioma em estudo e ativo; todos os dados viram inglês, sem perda; nível e limites atuais viram os do inglês |
| RF-017 | Verificação automatizada de que toda rota com identificador de termo, cartão, rodada ou áudio só enxerga dados do usuário autenticado |

| ID | Resumo |
|---|---|
| RN-001 | Idioma do termo é fixo (definido na captura) |
| RN-002 | Texto normalizado único por usuário **e idioma**; fusão só entre termos do mesmo idioma |
| RN-003 | Por idioma: nível CEFR, novos/dia, revisões/dia (os limites contam só os cartões do idioma). Globais: interesses, limite diário de custo de IA (um só), retenção, limiares de dominado e problemático, autoplay; franquia de TTS única |
| RN-004 | Idioma novo: nível escolhido (padrão `A1`), 10 novos/dia, 100 revisões/dia |
| RN-005 | Sempre ao menos um idioma em estudo e exatamente um ativo; usuário da CLI começa com o inglês; não há remoção |
| RN-006 | NFC antes das regras de normalização da E1 em termo, ocorrência, frase própria e texto da prática |
| RN-007 | A definição exibida segue o nível **atual** no idioma do termo; mudar o nível troca na hora, sem reprocessar; se a escolhida faltar, mostra a outra |
| RN-008 | Cada frase de exemplo informa a forma usada, que deve aparecer literalmente na frase; substitui a validação por flexões para todos os idiomas; a marcação da frente usa essa forma quando existe |
| RN-009 | Coreano: forma de dicionário (verbos/adjetivos em `-다`, substantivos sem partícula); expressões fixas como são usadas |
| RN-010 | Coreano: frases em 해요체, salvo termo próprio de outro nível de fala (então a frase usa esse nível e o registro o indica) |
| RN-011 | Contador do seletor = cartões que a sessão de hoje apresentaria naquele idioma; sem pendentes, sem número |
| RN-012 | Prática avaliada no sistema de escrita do idioma (Hangul); romanizado = não usa os termos + feedback pedindo Hangul |
| RN-013 | Idioma = código, nome em pt-BR, bandeira, instruções de enriquecimento e de avaliação, voz e campos específicos; incluir um idioma não muda telas além de rótulos e campos específicos |

**Critérios de aceite** (validados na T-020, exceto o 2, na T-018): (1) usuário existente vê tudo no inglês, sem perda; (2) enriquecimento de 5 a 10 palavras coreanas avaliado pela usuária antes de fechar o prompt; (3) a usuária adiciona o coreano, captura, recebe romanização, conjugações e definição em pt-BR, ouve a voz coreana, revisa e pratica em Hangul; (4) trocar no celular reflete no desktop; cada idioma só mostra os próprios dados; (5) limites de um idioma não afetam o outro; (6) `A2` → `B1` troca a definição exibida na hora; (7) todos os campos funcionam com o teclado coreano no celular Android; (8) nenhuma rota devolve ou altera dados de outro usuário; (9) feedback de alguns dias registrado e, no escopo, corrigido.

## 2. Modelos de Dados

### 2.1 Registro de idiomas (`domain/languages.py`, sem I/O)

```python
class Language(StrEnum):
    EN = "en"
    KO = "ko"

@dataclass(frozen=True)
class LanguageSpec:
    code: Language
    name_pt: str               # "Inglês", "Coreano" (RN-013)
    pronunciation_field: str   # chave no payload: "ipa_us" | "romanization"

LANGUAGES: Mapping[Language, LanguageSpec]
DEFAULT_LANGUAGE = Language.EN
DEFAULT_LANGUAGE_CEFR = CefrLevel.A1          # RN-004
```

Bandeira e rótulos da interface ficam no registro do frontend (§3.3); prompts no registro da aplicação (§3.1); voz na configuração (§2.6). `LANGUAGE_CODE_MAX = 8` (tamanho da coluna).

### 2.2 `user_languages` (novo; migração `0007`)

| Coluna | Tipo | Regra | Origem |
|---|---|---|---|
| `user_id` | uuid, FK `users.id` `ON DELETE CASCADE` | PK (1ª) | RN-005 |
| `language` | `String(8)` | PK (2ª); CHECK em `Language` | RF-002 |
| `cefr_level` | `String(2)` | CHECK em `CefrLevel` | RN-003, RN-004 |
| `new_cards_per_day` | smallint | CHECK `NEW_PER_DAY_MIN..MAX` (mesmas faixas de hoje) | RN-003 |
| `reviews_per_day` | smallint | CHECK `REVIEWS_PER_DAY_MIN..MAX` | RN-003 |
| `active` | bool, `server_default false` | índice único parcial `ux_user_languages_active` em `(user_id) WHERE active` | RN-005 |
| `created_at`, `updated_at` | timestamptz | `created_at` do `Clock`; `updated_at` no upsert | — |

Modelo ORM `adapters/db/models/user_language.py` (`UserLanguage`), exportado em `models/__init__.py`.

### 2.3 Alterações em tabelas existentes

| Tabela | Mudança | Migração | Origem |
|---|---|---|---|
| `terms` | `language String(8) NOT NULL` com CHECK; `server_default 'en'` só até a `0009`. `UniqueConstraint("user_id", "language", "normalized_text")` (nome `uq_terms_user_id_language_normalized_text`) no lugar da antiga | 0007, 0009 | RN-001, RN-002 |
| `practice_rounds` | `language String(8) NOT NULL` com CHECK; `server_default 'en'` até a `0009`; índice `(user_id, created_at)` trocado por `(user_id, language, created_at)` | 0007, 0009 | RF-015 |
| `example_sentences` | `used_form String(100) NULL` | 0007 | RN-008 |
| `user_settings` | Remove `cefr_level`, `new_cards_per_day`, `reviews_per_day` e seus CHECKs | 0008 | RN-003 |
| `term_enrichments.payload` | Em cada sentido, `definition_en` → `definition` | 0009 | RF-009 |

`cards`, `review_logs`, `occurrences`, `audio_clips`, `practice_round_terms`, `practice_attempts`, `provider_call_logs`: sem mudança.

**Migração `0007_languages`** (`revision="0007"`, `down_revision="0006"`), só acrescenta:
1. Cria `user_languages`.
2. `INSERT INTO user_languages (user_id, language, cefr_level, new_cards_per_day, reviews_per_day, active, created_at, updated_at) SELECT u.id, 'en', COALESCE(s.cefr_level, 'B1'), COALESCE(s.new_cards_per_day, 10), COALESCE(s.reviews_per_day, 100), true, now(), now() FROM users u LEFT JOIN user_settings s ON s.user_id = u.id` (RF-016: valores atuais, ou os padrões atuais `B1`/10/100 para quem não tem linha).
3. `terms.language` e `practice_rounds.language` com `server_default 'en'` (as linhas existentes ficam em inglês) e CHECK.
4. Troca a unicidade de `terms`; troca o índice de `practice_rounds`.
5. `example_sentences.used_form`.

Downgrade: apaga `practice_rounds` e `terms` com `language <> 'en'` (CASCADE leva cartões, ocorrências, frases, logs de revisão e termos da rodada), restaura unicidade e índice antigos, remove as colunas e a tabela.

**Migração `0008_language_settings`**: remove as três colunas de `user_settings`. Downgrade: recria as colunas (com os `server_default` e CHECKs atuais) e copia da linha `en` de `user_languages`.

**Migração `0009_language_payload`**: `UPDATE term_enrichments SET payload = jsonb_set(payload, '{senses}', (SELECT jsonb_agg((s - 'definition_en') || jsonb_build_object('definition', s->'definition_en')) FROM jsonb_array_elements(payload->'senses') s)) WHERE payload ? 'senses' AND jsonb_array_length(payload->'senses') > 0` (só sentidos que têm `definition_en`; os demais ficam como estão); `ALTER COLUMN language DROP DEFAULT` em `terms` e `practice_rounds`. Downgrade: renomeia de volta `definition` → `definition_en` (remove `definition_pt`) e recoloca o padrão `'en'`.

### 2.4 Enriquecimento por idioma (`domain/enrichment_schema.py`, Pydantic estrito: `extra="forbid"`, `str_strip_whitespace=True`)

Novo módulo (T-002) que substitui, na T-010, as classes de resposta de `domain/enrichment.py`.

**Base comum** (`BaseEnrichment`, campos de conteúdo opcionais para aceitar o "não reconhecido", como hoje):

| Campo | Tipo / limite | Mudança em relação à E2 |
|---|---|---|
| `recognized` | bool | Falso também quando o texto não é do idioma do termo (RF-013) |
| `canonical_form`, `is_spelling_correction`, `term_type`, `register`, `cefr_level`, `frequency`, `collocations`, `synonyms`, `antonyms`, `common_confusions`, `occurrence_senses` | como na E2 | — |
| `senses[]` | `part_of_speech` (≤30), **`definition`** (≤300, idioma estudado), **`definition_pt`** (≤300), `translation_pt` (≤200), `is_common` | `definition_en` → `definition`; `definition_pt` nova e obrigatória nas respostas novas (RF-009) |
| `example_sentences[]` (3–5) | `text` (≤300), `translation_pt` (≤300), `sense` (≥1), **`used_form`** (1–100) | `used_form` novo (RN-008) |

**Inglês** (`EnglishEnrichment(BaseEnrichment)`): `ipa_us` (≤200) e `inflections` (≤10 itens de até 200), ambos obrigatórios quando reconhecido (sem mudança de conteúdo).

**Coreano** (`KoreanEnrichment(BaseEnrichment)`):

| Campo | Tipo | Obrigatório (reconhecido) | Validação |
|---|---|---|---|
| `romanization` | str ≤200 | Sim | Romanização revisada |
| `conjugations` | `KoreanConjugations{dictionary, present_polite, past_polite, formal}` (cada 1–50) ou nulo | Sim se algum sentido tem `part_of_speech` em `{"verb", "adjective"}`; ausente nos demais | `dictionary == canonical_form` (após `normalize_term`) |
| `speech_level` | `SpeechLevel` (`informal_banmal`, `polite`, `honorific`) ou nulo | Não | — |

Regras adicionais do coreano: `term_type != phrasal_verb`; se o texto do termo (`EnrichmentRequest.term_text`) não tem nenhum caractere Hangul (blocos `U+AC00–U+D7A3`, jamo `U+1100–U+11FF`, `U+3130–U+318F`) e a resposta é `recognized: true`, é inválida ("the term is not Korean text; reply with recognized false").

`RESULT_MODELS: Mapping[Language, type[BaseEnrichment]]`; `PAYLOAD_EXCLUDE = {"recognized", "is_spelling_correction", "occurrence_senses", "example_sentences"}` (como hoje).

**Payload gravado** (JSONB): base (`canonical_form`, `term_type`, `senses[{part_of_speech, definition, definition_pt, translation_pt, is_common}]`, `register`, `cefr_level`, `frequency`, `collocations`, `synonyms`, `antonyms`, `common_confusions`) + inglês `ipa_us`, `inflections` | coreano `romanization`, `conjugations`, `speech_level`. Payloads antigos: sem `definition_pt` (após a `0009`, com `definition`).

### 2.5 Edição (RF-012)

`SensePatch(index, definition=None, definition_pt=None, translation_pt=None)`; `EnrichmentPatch(senses, pronunciation=None, term_type=None, register=None)`. `definition` e `definition_pt` obrigatórias quando enviadas (`field_required`, até 300; `too_long`); `pronunciation` vai para `LANGUAGES[language].pronunciation_field`, até 200 (`too_long`), vazia permitida como hoje no IPA; `term_type = phrasal_verb` num termo coreano → `EnrichmentInputError(INVALID_TERM_TYPE, "term_type")` (código novo `invalid_term_type`).

### 2.6 Configuração (`core/config.py`, `.env.example`)

| Variável | Padrão | Observação |
|---|---|---|
| `TTS_VOICE_EN` | `en-US-Chirp3-HD-Achird` | Substitui `TTS_VOICE` |
| `TTS_VOICE_KO` | `ko-KR-Chirp3-HD-Achernar` | Vazio = voz não configurada (§1.2) |
| `TTS_VOICE`, `TTS_LANGUAGE_CODE` | — | **Removidas** (o código do idioma vem do nome da voz) |

`AudioConfig.voice` → `AudioConfig.voices: Mapping[Language, str | None]` + função `voice_for(config, language) -> str | None`.

### 2.7 Mensagens da interface (pt-BR)

| Onde | Texto |
|---|---|
| Seletor, item final | "Estudar outro idioma" |
| Diálogo de adicionar | Título "Estudar outro idioma"; campo "Nível em *idioma*" (minúsculo: "Nível em coreano"), padrão `A1`; botão "Começar" |
| Seletor, contador | Número de cartões de hoje (some quando 0); `aria-label` "*N* cartões para revisar hoje" |
| Configurações | Seção "Idioma: *Nome*"; rótulo "Nível em *idioma*" (no lugar de "Nível de inglês"); os campos de novos/dia e revisões/dia mudam para essa seção com os mesmos textos |
| Captura (individual e lote) | Aviso "Salvo em *Nome*." só quando o idioma da resposta difere do idioma ativo exibido |
| Termo não reconhecido (RF-013) | "Não reconhecemos *X* como um termo em *idioma*. Se ele for de outro idioma, troque o idioma ativo e capture de novo; depois exclua este termo." |
| Rótulos de pronúncia | Inglês "Pronúncia (IPA)"; coreano "Romanização" |
| Conjugações | "Conjugações": "Dicionário", "Presente polido", "Passado polido", "Formal" |
| Nível de fala | `informal_banmal` "Informal (반말)", `polite` "Polido (존댓말)", `honorific` "Honorífico" |
| Edição | "Definição em *idioma*", "Definição em português" |
| Erros | `language_already_studied` "Você já estuda este idioma."; `language_not_studied` "Este idioma não está no seu perfil."; `invalid_language` "Idioma não suportado."; `invalid_term_type` "Tipo de termo inválido para este idioma." |

## 3. Componentes e Módulos

### 3.1 Backend — novos

| Módulo | Responsabilidade | Origem |
|---|---|---|
| `app/domain/languages.py` | §2.1; `displayed_definition(sense: Mapping[str, Any], level: CefrLevel) -> str` (§6.1); `LanguageSettings` (dataclass `cefr_level`, `new_cards_per_day`, `reviews_per_day`) + `validate_language_settings(...)` (mesmos códigos e faixas de hoje: `invalid_cefr`, os da revisão); `parse_language(value: str) -> Language` (levanta `LanguageInputError(INVALID_LANGUAGE)`) | RN-003, RN-004, RN-007, RN-013 |
| `app/domain/enrichment_schema.py` | §2.4, §2.5, §6.2: modelos por idioma, `enrichment_json_schema(language)`, `validate_result(raw, request, language)`, `to_payload(result)`, `apply_enrichment_patch(payload, patch, language)`, `pronunciation(payload, language)` | RF-008, RF-010, RF-012, RF-013, RN-008, RN-009 |
| `app/adapters/db/models/user_language.py` | `UserLanguage` (§2.2) | RN-005 |
| `app/application/languages/__init__.py`, `profile.py` | `get_active_language(db, user_id) -> Language` (sem linha ativa → `RuntimeError`); `studying_languages(db, user_id) -> list[Language]` (ordem de `created_at`); `language_settings(db, user_id, language) -> LanguageSettings` (sem linha → padrões da RN-004); `add_language(db, clock, user_id, language, cefr_level)`; `switch_language(db, clock, user_id, language)`; `ensure_default_language(db, clock, user_id)` (CLI) | RF-002, RF-003, RN-004, RN-005 |
| `app/application/languages/errors.py` | `LanguageAlreadyStudied`, `LanguageNotStudied` | RF-002, RF-003 |
| `app/application/languages/overview.py` | `languages_overview(db, scheduler?, user_id, now) -> LanguagesView(active, studying[(language, name, due_count)], available[(language, name)])`; `due_count` pela §6.4 | RF-001, RF-002, RN-011 |
| `app/api/v1/languages.py` + `schemas/languages.py` | Rotas da §4.1 (tag `languages`) | RF-001 a RF-003 |
| `ActiveLanguageDep` (`api/deps.py`) | `get_active_language` do usuário autenticado | RF-005, RF-006 |
| Prompts `application/enrichment/prompts/enrich_term_v3.md`, `enrich_term_v3.en.md`, `enrich_term_v3.ko.md` | §6.6 | RF-008, RF-013, RN-008 a RN-010 |
| Prompts `application/practice/prompts/evaluate_sentence_v2.md`, `evaluate_sentence_v2.en.md`, `evaluate_sentence_v2.ko.md` | §6.7 | RF-015, RN-012 |
| `tests/api/test_isolation.py` | §6.9 | RF-017 |

### 3.2 Backend — alterados

| Módulo | Mudança | Origem |
|---|---|---|
| `domain/terms.py` | `nfc(text)` (`unicodedata.normalize("NFC", ...)`) aplicado no início de `collapse_ws`/`display_text`/`normalize_term` e nos validadores que guardam texto livre (contexto e notas da captura, `validate_user_sentence` em `domain/enrichment.py`, `validate_attempt_text` em `domain/practice.py`, edição de ocorrência) | RN-006 |
| `domain/review.py` | `validate_review_settings` perde `new_cards_per_day`/`reviews_per_day` (passam à `validate_language_settings`); `ReviewSettings` mantém o formato (montado pela aplicação com global + idioma); `AiSentenceSource.used_form: str | None`; `select_front` usa `forms=(used_form,)` na frase da IA quando existe, senão `ai_forms` | RN-003, RN-008 |
| `domain/enrichment.py` | `ValidatedSettings` e `validate_settings` sem `cefr_level`; na T-010 perde `Sense`, `GeneratedSentence`, `EnrichmentResult`, `validate_result`, `to_payload`, `enrichment_json_schema`, `SensePatch`, `EnrichmentPatch`, `apply_enrichment_patch` (passam ao `enrichment_schema.py`); `EnrichmentErrorCode.INVALID_TERM_TYPE` | RN-003, RF-012 |
| `adapters/db/models/{term,practice,example_sentence,user_settings}.py` | §2.3 | — |
| `application/auth/create_user.py`, `cli/__main__.py` (`seed-dev`) | Criam o inglês ativo com os padrões da RN-004 (`ensure_default_language`) | RN-005 |
| `application/enrichment/settings.py`, `settings_view.py`; `api/v1/settings.py`, `schemas/settings.py` | Globais + bloco do idioma (§4.2) | RF-007, RN-003 |
| `application/review/settings.py` | `get_review_settings(db, user_id, language)` combina globais e `language_settings` | RN-003 |
| `application/terms/{capture,bulk_import,list_terms,update_term,get_term,dto}.py`; `api/v1/terms.py`, `schemas/terms.py` | Captura e lote no idioma ativo (`language` na resposta); lista, busca, filtros e prévia do lote no idioma ativo; colisão no mesmo idioma (nome da restrição novo); detalhe com `language` | RF-005, RF-006, RN-001, RN-002 |
| `application/enrichment/{process,prompt,merge,reprocess,edit}.py`; `api/v1/enrichment.py`, `schemas/enrichment.py` | Prompt, schema, nível e colisão pelo idioma do termo; `used_form` gravado; fusão só com alvo do mesmo idioma; "reprocessar falhas" no idioma ativo; edição por idioma | RF-008, RF-012, RN-002, RN-008 |
| `application/review/{session,grade,undo,dto}.py`; `api/v1/review.py`, `schemas/review.py` | Candidatos e contadores do dia por idioma; nota/desfazer com o idioma do cartão; verso com `display_definition`, `pronunciation`, `speech_level` | RF-005, RF-009 a RF-011, RN-003 |
| `application/practice/{draw,submit,evaluate,prompt,history,dto,suggestion_audio}.py`; `api/v1/practice.py`, `schemas/practice.py` | Sorteio, recentes e histórico no idioma ativo; rodada com o idioma dos termos; prompt e nível do idioma; `SenseOut.definition` exibida | RF-005, RF-009, RF-015, RN-012 |
| `ports/tts.py`, `adapters/tts/google_cloud.py` | `synthesize(text, voice)`; sem propriedade `voice`; `languageCode = "-".join(voice.split("-")[:2])` | RF-014 |
| `application/audio/{process,reconcile,lookup}.py`; `domain/audio.py`; todos os chamadores de `audio_refs` | Voz do idioma do item (§6.5) | RF-014 |
| `core/config.py`, `core/container.py`, `.env.example` | §2.6 | RF-014 |
| `api/v1/errors.py`, `schemas/terms.py` (`ErrorCode`) | Códigos novos (§4.6) | — |
| `tests/factories.py`, `tests/fakes/tts.py` | `make_term(language=...)`, `make_user_language(...)`; `FakeTTSProvider.synthesize(text, voice)` registra a voz | — |

### 3.3 Frontend

| Módulo | Responsabilidade | Origem |
|---|---|---|
| `features/languages/languages.ts` | Registro da interface: código → componente da bandeira (`country-flag-icons/react/3x2/US`, `.../KR`), rótulo da pronúncia, rótulos do nível de fala e das conjugações; `languageName(code, languages)` | RF-004, RF-010, RN-013 |
| `features/languages/Flag.tsx` | Bandeira com `aria-hidden` e tamanho fixo (proporção 3:2) | RF-004 |
| `features/languages/useLanguages.ts` | `languagesQueryOptions()` (`GET /languages`); `useSwitchLanguage`, `useAddLanguage`: em sucesso, `queryClient.setQueryData` do `/languages`, `queryClient.invalidateQueries()` (todas, menos `/auth/me`) e, se a rota atual é `/terms/$termId` ou `/practice/rounds/$roundId`, `navigate({ to: "/terms" })` | RF-001 a RF-003 |
| `features/languages/LanguageSwitcher.tsx` | Botão no cabeçalho (bandeira + nome); menu com os idiomas em estudo (bandeira, nome, contador) e "Estudar outro idioma" (só se `available` não é vazio) | RF-001, RF-002, RN-011 |
| `features/languages/AddLanguageDialog.tsx` | Escolha do idioma (lista de `available`) e do nível (padrão `A1`) | RF-002 |
| `lib/ime.ts` | `preventImeEnter(event: KeyboardEvent<HTMLFormElement>)`; `textLength(text)` = `text.normalize("NFC").length` | Edge cases do IME, critério 7 |
| `components/layout/AppShell.tsx` | Seletor no cabeçalho (ao lado da marca; no celular, na 1ª linha) | RF-001 |
| `features/terms/CaptureForm.tsx`, `BulkImport.tsx` | Aviso "Salvo em *Nome*." (§2.7) | Edge case |
| `features/settings/SettingsForm.tsx`, `review-settings.ts` | Seção do idioma ativo | RF-007 |
| `features/enrichment/EnrichmentView.tsx` + `EnglishFields.tsx` / `KoreanFields.tsx` | `display_definition`, pronúncia com rótulo, campos específicos | RF-009, RF-010 |
| `features/enrichment/EnrichmentEditForm.tsx` | Duas definições por sentido + pronúncia com o rótulo do idioma | RF-012 |
| `features/enrichment/EnrichmentNotices.tsx` | Mensagem da RF-013 com o idioma do termo | RF-013 |
| `features/review/CardBack.tsx` | `definition` exibida; pronúncia; nível de fala (coreano) | RF-009 a RF-011 |
| `features/practice/DrawnTerms.tsx`, `features/terms/OccurrenceItem.tsx` | Definição exibida | RF-009 |
| Todos os `<form>` (`CaptureForm`, `BulkImport`, `TermEditForm`, `OccurrenceEditForm`, `SentenceForm`, `EnrichmentEditForm`, `AttemptForm`, `SettingsForm`, `LoginForm`, `AddLanguageDialog`, busca do `TermListToolbar` se for `<form>`) | `onKeyDown={preventImeEnter}`; contadores com `textLength` | Critério 7 |
| `src/test/handlers.ts`, `features/*/test-data.ts` | Handlers e dados com `language` e os campos novos | — |

Dependência nova: `country-flag-icons` (versão fixa no lockfile).

### 3.4 Infra, configuração e documentação

| Item | Mudança | Tarefa |
|---|---|---|
| `.env.example` | `TTS_VOICE_EN`, `TTS_VOICE_KO`; saem `TTS_VOICE`, `TTS_LANGUAGE_CODE` | T-012 |
| `deploy/README.md` | Variáveis novas; rollback desta entrega exige `alembic downgrade 0006` antes da imagem anterior (apaga o coreano) | T-019 |
| `docs/adr/0019-study-languages-as-courses.md` (novo), `0015`, `0017`, `README.md` | §1.2 | T-019 |
| `docs/project-overview.md` | Visão "aprender idiomas, inglês primeiro"; F-21 no escopo; domínio (`UserLanguage`, idioma no termo e na rodada); schema de enriquecimento (§11.2) por idioma; funcionalidades futuras (lacuna, múltipla escolha, pronúncia, palavras frequentes) consideram o idioma do termo (FRD §9); roadmap | T-019 |
| `docs/delivery-plan.md` | Seção "Vários idiomas (F-21)" depois da E5, antes do bloco em espera | T-019 |
| `AGENTS.md` | Projeto (vários idiomas), linha do ADR 0019 | T-019 |
| `docs/multi-language/frd-multi-language.md` | Status (versão 1.1, decisões da §11 resolvidas no blueprint) | T-019 |

## 4. Interfaces

Todas sob `/api/v1`, com sessão (401 sem ela) e `verify_origin` nas mutações (já aplicado pelo `api_v1_router`).

### 4.1 Idiomas (`api/v1/languages.py`, tag `languages`)

`LanguagesOut = {active: Language, studying: [{language, name, due_count}], available: [{language, name}]}` (`studying` em ordem de adição; `available` em ordem do registro).

| Rota | Entrada | Saída | Comportamento | Erros |
|---|---|---|---|---|
| `GET /languages` | — | `LanguagesOut` | §6.4 para cada idioma em estudo | 401 |
| `POST /languages` | `{language: str, cefr_level: str}` | 201 `LanguagesOut` | `parse_language`, `validate_language_settings` (padrões da RN-004), insere e troca (§5.1) | 422 `invalid_language` (`field="language"`), 422 `invalid_cefr`; 409 `language_already_studied` |
| `PUT /languages/active` | `{language: str}` | `LanguagesOut` | `switch_language` (§5.1); escolher o já ativo é aceito (sem mudança) | 422 `invalid_language`, `language_not_studied` |

### 4.2 Configurações (`GET`/`PUT /settings`, alterado)

`SettingsResponse`: globais atuais (`interests`, `daily_cost_limit_usd`, `spent_today_usd`, `avg_cost_per_term_usd`, `desired_retention`, `mastered_stability_days`, `leech_lapses`, `autoplay_term`, `autoplay_sentence`) + `language: {language, name, cefr_level, new_cards_per_day, reviews_per_day}` do idioma ativo. Saem `cefr_level`, `new_cards_per_day`, `reviews_per_day` do nível superior.

`SettingsUpdateRequest`: globais + `language: {language: str, cefr_level: str, new_cards_per_day: int, reviews_per_day: int}`. O idioma vem no corpo (a tela salva o idioma que exibiu); fora do perfil → 422 `language_not_studied`. Validação com os códigos atuais (`invalid_cefr`, faixas da revisão). Atualiza a linha de `user_languages` e o upsert global de `user_settings` numa transação. Não reprocessa termos (RN-007: a definição exibida muda na próxima leitura).

### 4.3 Termos e enriquecimento (alterados)

| Rota | Mudança |
|---|---|
| `POST /terms` | Termo no idioma ativo; `CaptureResponse` ganha `language` |
| `POST /terms/bulk/preview`, `POST /terms/bulk` | "Já existe" e inserção no idioma ativo; `BulkSummaryResponse` e `BulkPreviewResponse` ganham `language` |
| `GET /terms` | Só termos do idioma ativo (lista, busca, filtros, contagens) |
| `GET /terms/{term_id}` | Por id do usuário, qualquer idioma; `TermDetailResponse` ganha `language`; payload §4.5 |
| `PATCH /terms/{term_id}` | Colisão de texto só no mesmo idioma |
| `PATCH /terms/{term_id}/enrichment` | `senses[{index, definition?, definition_pt?, translation_pt?}]`, `pronunciation?` (troca `ipa`), `term_type?`, `register?`; 422 `invalid_term_type` |
| `POST /terms/{term_id}/merge` | Só há proposta entre termos do mesmo idioma; alvo de outro idioma → 409 `no_merge_proposal`, como hoje para alvo que não é o da proposta |
| `POST /terms/reprocess-failed` | Só termos `failed` do idioma ativo |

### 4.4 Revisão e prática (alteradas)

| Rota | Mudança |
|---|---|
| `GET /review/session` | Candidatos, contadores do dia e limites do idioma ativo |
| `POST /cards/{card_id}/reviews`, `POST /reviews/{review_id}/undo` | A próxima sessão devolvida é a do idioma do termo do cartão |
| Cartão (`ReviewCard`) | `term.ipa` → `term.pronunciation` (IPA ou romanização) + `term.speech_level` (nulo no inglês); `BackSense.definition_en` → `BackSense.definition` (a exibida, RN-007) |
| `POST /practice/draws` | Elegíveis e recentes do idioma ativo; `SenseOut.definition_en` → `SenseOut.definition` (exibida) |
| `POST /practice/attempts` | 1º envio: todos os `term_ids` do mesmo idioma (senão 422 `practice_request_invalid`, código existente), que vira `practice_rounds.language`; avaliação com o prompt e o nível desse idioma; envio numa rodada existente usa o idioma dela |
| `GET /practice/rounds` | Só rodadas do idioma ativo |
| `GET /practice/rounds/{round_id}` | Por id do usuário, qualquer idioma |

### 4.5 Payload do enriquecimento na API (`EnrichmentPayloadResponse`, alterado)

```
canonical_form, term_type, register, cefr_level, frequency, collocations, synonyms, antonyms, common_confusions
senses: [{part_of_speech, definition, definition_pt | null, display_definition, translation_pt, is_common}]
pronunciation: str | null        # ipa_us (en) ou romanization (ko)
inflections: list[str] | null    # só en
conjugations: {dictionary, present_polite, past_polite, formal} | null   # só ko (verbos/adjetivos)
speech_level: "informal_banmal" | "polite" | "honorific" | null          # só ko
```

Sai `ipa_us`. `display_definition` pela §6.1 com o nível atual do usuário no idioma do termo.

### 4.6 Códigos de erro novos

| Código | Status | Exceção → handler |
|---|---|---|
| `invalid_language` | 422 | `LanguageInputError` (domínio) |
| `language_already_studied` | 409 | `LanguageAlreadyStudied` |
| `language_not_studied` | 422 | `LanguageNotStudied` |
| `invalid_term_type` | 422 | `EnrichmentInputError(INVALID_TERM_TYPE)` (handler existente do enriquecimento) |

Os três primeiros entram em `ErrorCode` e `_SIMPLE_ERRORS`; mensagens no frontend (§2.7).

### 4.7 TTS (port)

```python
class TTSProvider(Protocol):
    @property
    def provider(self) -> str: ...
    async def synthesize(self, text: str, voice: str) -> TTSResult: ...
```

`GoogleCloudTTS(credentials_file, timeout_seconds, ...)` sem `voice`/`language_code`. O log da chamada grava `model=voice` (como hoje, mas da voz do clip).

### 4.8 Logs

`language_added` (`language`), `language_switched` (`language`); `enrichment_*` e `practice_*` ganham `language`. Nenhum texto do usuário.

## 5. Gestão de Estado

### 5.1 Idiomas do perfil (FRD §6.1)

| Estado do idioma suportado | Ação | Resultado | Implementação |
|---|---|---|---|
| Fora do perfil | Adicionar (RF-002) | Em estudo e ativo | `add_language`: `INSERT` (a PK recusa duplicata → `LanguageAlreadyStudied`) e `switch_language` na mesma transação |
| Em estudo, não ativo | Escolher no seletor | Ativo; o anterior fica em estudo | `switch_language` |
| Ativo | Escolher outro | Em estudo | `switch_language` |
| Em estudo | Remover | Não existe | — |

`switch_language(db, clock, user_id, language)`:
```text
linhas = SELECT * FROM user_languages WHERE user_id = :u FOR UPDATE   # serializa trocas simultâneas
se language não está em linhas: LanguageNotStudied
UPDATE user_languages SET active = false, updated_at = now WHERE user_id = :u AND active
UPDATE user_languages SET active = true,  updated_at = now WHERE user_id = :u AND language = :l
commit
```
Dois comandos: o índice único parcial é checado linha a linha, e um único `UPDATE ... SET active = (language = :l)` pode acusar dois ativos no meio do comando.

### 5.2 Concorrência e corridas (FRD §7)

| Situação | Comportamento |
|---|---|
| Idioma trocado em outro aparelho, tela aberta | A tela continua com os dados carregados até a próxima navegação, recarga ou refetch (React Query); nota, desfazer, suspensão, edição e envio de rodada existente usam o idioma do item |
| Captura logo depois da troca em outro aparelho | O termo vai para o idioma ativo no servidor; `CaptureResponse.language` ≠ idioma exibido → aviso "Salvo em *Nome*." |
| Sessão de revisão aberta e troca no seletor | `invalidateQueries` descarta a sessão em cache e monta a do novo idioma; notas já dadas estão gravadas |
| Rodada em andamento e troca | A tela de prática é recarregada (novo sorteio); o texto não enviado é descartado; rodadas enviadas ficam no histórico do idioma delas |
| Dois "adicionar" simultâneos do mesmo idioma | A PK recusa o segundo (`language_already_studied`) |
| Trocas simultâneas | `FOR UPDATE` serializa; vence a última |
| Enriquecimento de um termo enquanto o usuário troca de idioma | O worker usa `term.language` (RF-008) |

Os estados do termo, do cartão, do áudio e da rodada não mudam.

## 6. Lógica de Negócio

### 6.1 Definição exibida (`domain/languages.displayed_definition`; RN-007, RF-009)

```text
displayed_definition(sense, level):
  pt     = sense.get("definition_pt") or None
  target = sense.get("definition") or None
  preferida, outra = (pt, target) se level in {A1, A2} senão (target, pt)
  return preferida or outra or ""
```

Chamada na leitura (detalhe, verso, sorteio da prática, ocorrência) com `language_settings(db, user_id, term.language).cefr_level`. Nada é gravado: mudar o nível troca a exibição na próxima leitura.

### 6.2 Validação do enriquecimento (`domain/enrichment_schema.validate_result`; RF-013, RN-008, RN-009, §2.4)

```text
validate_result(raw, request, language):
  result = RESULT_MODELS[language].model_validate_json(raw)   # erros → EnrichmentValidationError (mensagem em inglês)
  se não reconhecido: ok
  obrigatórios = comuns (como hoje, sem ipa_us/inflections) + do idioma (en: ipa_us, inflections; ko: romanization)
  regras atuais: canonical_form com letra/dígito; 1–5 sentidos comuns primeiro; occurrence_senses; sentido incomum só se usado
  frases (substitui _check_sentences):
    para cada frase i: sentido existe;
      forma = casefold(nfc(unify_quotes(used_form))); texto = casefold(nfc(unify_quotes(text)))
      forma ∉ texto → "example_sentences.{i}: used_form must appear exactly in text"
  ko:
    sem Hangul em request.term_text → "the term is not Korean text; reply with recognized false"
    term_type == phrasal_verb → "phrasal_verb does not apply to Korean"
    precisa = algum sentido com part_of_speech.casefold() in {"verb", "adjective"}
    precisa e conjugations é nulo → "conjugations is required for verbs and adjectives"
    não precisa e conjugations não é nulo → "conjugations must be absent for this term"
    conjugations e normalize_term(conjugations.dictionary) != normalize_term(canonical_form) → "conjugations.dictionary must equal canonical_form"
```

O conversor atual ("não reconhecido com `canonical_form` vira correção") continua na base; a regra "sem Hangul" do coreano pega o caso em que a IA traduziria em vez de corrigir.

### 6.3 Processamento por idioma (`application/enrichment/process.py`; RF-008, RN-002, RN-008)

```text
claim_next: termo reservado como hoje
  level = language_settings(db, term.user_id, term.language).cefr_level
  prompt = build_prompt(language=term.language, term_text, occurrences, cefr_level=level, interests=global)
run_processing: schema = enrichment_json_schema(language); validate_result(..., language)
apply_result:
  _find_colliding: mesmo user_id, mesmo language, normalized_text igual, id diferente
  _upsert_enrichment: payload = to_payload(result); prompt_version = f"enrich_term.v3.{language}"
  _replace_ai_sentences: grava used_form de cada frase
  IntegrityError da unicidade: nome novo uq_terms_user_id_language_normalized_text
```

### 6.4 Contador do seletor (`application/languages/overview.py`; RN-011)

```text
para cada idioma em estudo (ordem de adição):
  settings = get_review_settings(db, user_id, language)
  candidatos = _candidates(db, user_id, language); contadores = day_counters(db, user_id, now, language)
  due_count = plan_session(candidatos, contadores, settings, now).summary.total   # mesma função da sessão
```

Mesma regra da sessão de revisão, sem montar o cartão. `_candidates` e `day_counters` ganham o parâmetro `language` na T-007 (filtro `Term.language == language`, via join `Card → Term`; `review_logs` via `Card`).

### 6.5 Voz por idioma (`application/audio/*`; RF-014)

```text
voice_for(config, language) -> config.voices.get(language)   # None = não configurada

_desired_texts:
  termos com enriquecimento: (user_id, voice_for(term.language), texto) para termo, frases e contextos
  tentativas: (user_id, voice_for(round.language), suggested_text)
  ignora entradas com voz None
  identidade = (user_id, voice, text_hash)

reconcile: clip mantido se (user_id, voice, hash) ∈ desejados; senão removido (cobre troca de voz por idioma)
claim_next_audio devolve a voz do clip; run_synthesis chama tts.synthesize(text, clip.voice)
audio_refs(db, user_id, voice: str | None, texts): voice None → todos AudioRef(status=failed, clip_id=None)
chamadores: voz do idioma do termo (detalhe, cartão, próximo cartão), da rodada (histórico, envio)
suggestion_audio: voz da rodada; None → não sintetiza, devolve failed
```

### 6.6 Prompt do enriquecimento (`enrich_term_v3*.md`; RF-008, RF-013, RN-008 a RN-010)

`build_prompt(language, ...)`: `system = base.format(language_name=..., ...) + "\n\n" + seção do idioma` (com `@cache` por idioma); a mensagem do usuário como hoje, com `Language: Korean` antes de `Term:`. Conteúdo:

- **Base** (derivada do `enrich_term_v2.md`, sem o que é do inglês): lexicógrafo para falante de português do Brasil aprendendo *{language}*; reconhecimento (`recognized: false` sem nenhum outro campo quando o texto não é um termo **em *{language}*** e não há grafia plausível nesse idioma; **nunca traduzir** um termo de outro idioma); correção de grafia; forma canônica (regra do idioma na seção); sentidos com **`definition` em *{language}* simples para o nível** e **`definition_pt` em português do Brasil simples**, sem usar o próprio termo; `translation_pt`; occurrence senses; `example_sentences` com **`used_form` = o trecho exato da frase em que o termo aparece, copiado caractere por caractere**; confusões comuns (falsos cognatos com o português só quando existem no idioma); limites (definições 300, `used_form` 100, demais como hoje).
- **Inglês** (`.en.md`): forma canônica atual (lema, sem "to", minúsculas); `ipa_us` americano entre barras; `inflections`; confusões incluindo falsos cognatos.
- **Coreano** (`.ko.md`): reconhecido só para texto em Hangul que é termo coreano; forma de dicionário (verbos e adjetivos em `-다`, substantivos sem partícula; expressões fixas como são usadas) (RN-009); `part_of_speech` em inglês ("verb", "adjective", "noun", ...); `romanization` na romanização revisada (Revised Romanization of Korean); `conjugations` só para verbos e adjetivos (dicionário, 해요체 presente, 해요체 passado, 합니다체); `speech_level` só quando o termo é próprio de um nível; frases em 해요체, salvo termo de outro nível (RN-010); vocabulário de apoio simples para iniciantes; sem `phrasal_verb`; confusões: palavras parecidas na escrita, no som ou no sentido; sem hanja.

A versão final do coreano passa pela avaliação da usuária (T-018, critério 2).

### 6.7 Prompt da avaliação (`evaluate_sentence_v2*.md`; RF-015, RN-012)

Base = `evaluate_sentence_v1.md` com *{language}* no lugar de "English" (professor de *{language}*; termos e texto em *{language}*; feedback em pt-BR). Seção do inglês: regras atuais de flexões ("gave up" conta como "give up"); `sense_used` em inglês. Seção do coreano: conjugações e partículas contam como o termo (`먹었어요` é uso de `먹다`); **texto romanizado não é resposta válida**: cada termo fica `wrong` e o comentário explica, em pt-BR, que a resposta deve ser escrita em Hangul (RN-012); `sense_used` em português do Brasil; versão sugerida em 해요체. A mensagem do usuário ganha `Language: {name}`; o nível é o do idioma da rodada. Versão `evaluate_sentence.v2.{language}`.

### 6.8 Normalização Unicode (`domain/terms.nfc`; RN-006)

`nfc(s) = unicodedata.normalize("NFC", s)`, aplicado antes de qualquer outra regra em termo, ocorrência (texto original e frase de contexto), notas, frase própria e texto da prática. Assim `ᄉ` + `ᅡ` e `사` geram o mesmo `normalized_text` (a captura acusa termo existente). Dados antigos não são renormalizados (inglês em ASCII na prática; risco na §9).

### 6.9 Isolamento entre usuários (`tests/api/test_isolation.py`; RF-017)

Fixture que cria, para `other_user`, um termo com ocorrência, frase própria, enriquecimento, cartão, log de revisão, rodada com tentativa e gravação, e um clip pronto. Teste parametrizado com `auth_client` (usuário A) chamando, com os ids do outro usuário, cada rota que recebe identificador:

`GET/PATCH/DELETE /terms/{id}`; `PUT/DELETE /terms/{id}/occurrences/{oid}`; `PATCH /terms/{id}/enrichment`; `POST /terms/{id}/sentences`; `PATCH/DELETE /terms/{id}/sentences/{sid}`; `POST /terms/{id}/reprocess`; `POST /terms/{id}/merge` (termo do outro, e alvo do outro com termo próprio); `POST /terms/{id}/merge/dismiss`; `POST /cards/{cid}/reviews`; `PATCH /cards/{cid}`; `POST /reviews/{rid}/undo`; `POST /practice/attempts` (com `term_ids` do outro e com `round_id` do outro); `GET/DELETE /practice/rounds/{id}`; `PUT /practice/attempts/{aid}/recording`; `GET /practice/recordings/{rec_id}`; `GET /audio/{clip_id}`; `POST /audio/{clip_id}/retry`.

Esperado: 404 (ou o código de "não encontrado" atual da rota) e nenhuma linha do outro usuário alterada (comparação antes/depois). Mais: `GET /terms`, `/practice/rounds`, `/review/session`, `/languages` e `/settings` não mostram nada do outro usuário. Um teste a mais garante que a lista parametrizada cobre todas as rotas com parâmetro de caminho (inspeciona `app.routes`), para que uma rota nova sem teste quebre o CI.

### 6.10 Envio com teclado coreano (`lib/ime.ts`; critério 7)

```ts
export function preventImeEnter(event: KeyboardEvent<HTMLFormElement>) {
  // Safari envia o Enter que confirma a composição depois do compositionend, com isComposing false.
  if (event.key === "Enter" && (event.nativeEvent.isComposing || event.keyCode === 229)) {
    event.preventDefault();
  }
}
```

Em `<textarea>` o Enter continua inserindo quebra de linha (o `preventDefault` só age durante a composição). O botão "Enviar" lê o estado controlado: ao tocar no botão, o navegador encerra a composição (blur) antes do clique, então a última sílaba está no estado. Contadores: `textLength`.

## 7. Tarefas de Implementação

Em todas as tarefas: `just lint`, `just typecheck` e os testes relevantes passam; tarefas que mudam rotas ou schemas terminam com `just gen-client` e ajustam o frontend para compilar (tipos e testes). **Nenhum teste chama o Gemini nem o Cloud TTS**. Nenhum texto do usuário nos logs.

### 7.1 Sessões de desenvolvimento

A F-21 vai num único PR (`feat/F-21-multi-language`). Cada sessão roda numa conversa nova (ou num agente novo do workflow), com a skill `feature-development`, e termina num ponto estável com commit. Sessões pequenas, uma tarefa Alta no máximo (primeiro uso do workflow com Sonnet no implementador).

| Sessão | Tarefas | Entrega | Leitura inicial | Modo |
|---|---|---|---|---|
| 1 | T-001 | Registro de idiomas, NFC, definição exibida e validação das configurações por idioma (domínio) | §1.2, §1.5, §2.1, §3.1–§3.2 (linhas de `domain/`), §6.1, §6.8, §7 (T-001); `domain/{terms,review,enrichment,practice}.py`, `tests/unit/test_{terms,review,enrichment}_domain.py` | autônoma |
| 2 | T-002 | Schema do enriquecimento por idioma, validação e patch (domínio, ainda sem uso) | §1.2, §2.4, §2.5, §6.2, §7 (T-002); `domain/enrichment.py`, `domain/llm_schema.py`, `tests/unit/test_enrichment_domain.py` | autônoma |
| 3 | T-003, T-004 | Migração `0007`, modelos, idioma padrão na CLI, perfil de idiomas na aplicação | §2.2, §2.3 (0007), §3.1 (`application/languages`), §5.1, §7 (T-003, T-004); `adapters/db/models/{user_settings,term,practice,example_sentence}.py`, `migrations/versions/0006_practice.py`, `application/auth/create_user.py`, `cli/__main__.py`, `tests/factories.py`, `tests/integration/test_migrations.py`, `api/deps.py` | autônoma |
| 4 | T-005 | Configurações por idioma (API, migração `0008`, tela) | §2.3 (0008), §2.7, §4.2, §7 (T-005); `application/enrichment/{settings,settings_view,process,budget}.py`, `application/review/settings.py`, `application/practice/submit.py`, `api/v1/{settings,errors}.py`, `schemas/settings.py`, `features/settings/*` | autônoma |
| 5 | T-006 | Termos, captura, lote, fusão e colisões no idioma ativo (`gen-client`) | §4.3, §5.2, §6.3 (colisão), §7 (T-006); `application/terms/*`, `application/enrichment/{process,merge,reprocess}.py`, `api/v1/{terms,enrichment}.py`, `schemas/terms.py` | autônoma |
| 6 | T-007, T-008 | Revisão e prática recortadas por idioma | §4.4, §5.2, §6.4, §7 (T-007, T-008); `application/review/{session,grade,undo}.py`, `api/v1/review.py`, `application/practice/{draw,submit,history}.py`, `api/v1/practice.py` | autônoma |
| 7 | T-009 | API de idiomas com contadores (`gen-client`) | §4.1, §4.6, §5.1, §6.4, §7 (T-009); `application/languages/*`, `application/review/session.py`, `api/v1/{router,errors}.py`, `schemas/terms.py` | autônoma |
| 8 | T-010 | Enriquecimento por idioma: prompts v3, processamento, `used_form`, migração `0009` (`gen-client`) | §1.2, §2.3 (0009), §2.4, §6.2, §6.3, §6.6, §7 (T-010); `application/enrichment/{prompt,process}.py`, `prompts/enrich_term_v2.md`, `domain/{enrichment,enrichment_schema,review}.py`, `application/review/session.py`, `application/practice/draw.py`, `schemas/{enrichment,review,practice}.py` | autônoma |
| 9 | T-011 | Exibição e edição por idioma na API (`gen-client`) | §4.3–§4.5, §6.1, §7 (T-011); `application/terms/get_term.py`, `application/enrichment/edit.py`, `application/review/{session,dto}.py`, `application/practice/draw.py`, `schemas/{enrichment,review,practice}.py`, `api/v1/errors.py` | autônoma |
| 10 | T-012 | Áudio com a voz do idioma | §1.2, §2.6, §4.7, §6.5, §7 (T-012); `ports/tts.py`, `adapters/tts/google_cloud.py`, `application/audio/*`, `application/practice/suggestion_audio.py`, `core/{config,container}.py`, `workers/loop.py`, `tests/fakes/tts.py` | autônoma |
| 11 | T-013, T-014 | Avaliação da prática por idioma; suíte de isolamento | §6.7, §6.9, §7 (T-013, T-014); `application/practice/{prompt,evaluate,submit}.py`, `prompts/evaluate_sentence_v1.md`, `tests/api/conftest.py`, `api/v1/*.py` | autônoma |
| 12 | T-015 | Seletor de idioma, bandeiras e "Estudar outro idioma" | §2.7, §3.3, §4.1, §5.2, §7 (T-015); `components/layout/AppShell.tsx`, `api/client.ts`, `features/terms/{CaptureForm,BulkImport}.tsx`, `src/test/handlers.ts` | autônoma |
| 13 | T-016 | Detalhe, verso, prática e edição por idioma (frontend) | §2.7, §3.3, §4.4, §4.5, §7 (T-016); `features/enrichment/*`, `features/review/CardBack.tsx`, `features/practice/DrawnTerms.tsx`, `features/terms/{OccurrenceItem,error-messages}.ts*` | autônoma |
| 14 | T-017 | Formulários seguros para o teclado coreano | §1.3, §6.10, §7 (T-017); todos os `<form>` da §3.3 | autônoma |
| 15 | T-018 | Prompt do coreano avaliado pela usuária (critério 2) | §6.6, §7 (T-018); `prompts/enrich_term_v3*.md` | manual |
| 16 | T-019 | Documentação, ADRs e abertura do PR | §1.2, §3.4, §9, §10, §7 (T-019); `docs/`, `AGENTS.md`, `deploy/README.md` | manual |
| — | T-020 | Produção e feedback (operacional, com o usuário) | Após o merge | operacional |

**Execução autônoma** das sessões 1 a 14 (o blueprint precisa estar commitado antes). Pelo limite de uso, em dois lotes:
```
/blueprint-sessions docs/multi-language/blueprint-multi-language.md 1 2 3 4 5 6 7
/blueprint-sessions docs/multi-language/blueprint-multi-language.md 8 9 10 11 12 13 14
```
(acrescente `--fix-medium` para corrigir também os achados médios da revisão; `--opus` volta o implementador para o Opus). As checagens manuais abaixo viram pendências no relatório do workflow.

**Abertura manual** (trocando número e tarefas):
> Implemente a sessão *N* do blueprint `docs/multi-language/blueprint-multi-language.md` (T-xxx, T-yyy) com a skill feature-development.

**Encerramento de toda sessão:** `just lint`, `just typecheck` e `just test` verdes (`just gen-client` nas sessões 4, 5, 7, 8, 9 e onde mais a API mudar); commit (no workflow, feito pelo agente de commit; na sessão manual, apresentado ao usuário e feito só após aprovação); desvios registrados no corpo do commit e numa nota "Ajuste na implementação" na tarefa correspondente deste blueprint; memória `multi-language` atualizada pelo agente principal ao fim.

**Checagens manuais (pendências):**
- **Sessão 3**: `just migrate` no banco local com dados reais da E5: o usuário vê tudo no inglês; `alembic downgrade -1` e `upgrade head` de novo sem erro.
- **Sessão 8**: com a chave local do Gemini, capturar 2 termos em inglês e 2 em coreano (`/docs` ou `curl`, depois de adicionar o coreano pela API da sessão 7): payload com `definition_pt`, `used_form`, romanização e conjugações; um termo em inglês capturado no coreano vai para `unrecognized`.
- **Sessão 10**: com a credencial local do TTS, o worker gera o áudio de um termo coreano com a voz Achernar e o de um termo inglês com a Achird.
- **Sessão 11**: com a chave local, uma frase em Hangul e uma romanizada (feedback pedindo Hangul).
- **Sessão 12**: no navegador, trocar de idioma, adicionar o coreano, conferir contadores, voltar para a lista a partir do detalhe; trocar em outra aba e recarregar.
- **Sessão 13**: detalhe e verso em inglês e em coreano; mudar o nível de `A2` para `B1` e ver a definição trocar.
- **Sessão 14**: no celular Android (PWA, pela rede local com HTTPS ou depois do deploy) e no Chrome do desktop com teclado coreano: captura, busca, frase própria, edição, prática; Enter durante a composição não envia; a última sílaba entra no envio; contadores certos.

**Tarefas operacionais (fora das sessões):**
- **Antes do merge (T-020)**: no `.env` da VPS, trocar `TTS_VOICE` por `TTS_VOICE_EN` (ou remover, o padrão é o mesmo) e remover `TTS_LANGUAGE_CODE`; `TTS_VOICE_KO` só se quiser outra voz.
- **Depois do deploy (T-020)**: criar a conta da usuária do coreano se ainda não existir (ela já tem conta); acompanhar alguns dias de uso (critério 9).

### 7.2 Fase A — Domínio

#### T-001 — Idiomas, NFC, definição exibida e configurações por idioma

- **O que**: `app/domain/languages.py` (§2.1, §3.1: `Language`, `LanguageSpec`, `LANGUAGES`, `DEFAULT_LANGUAGE`, `DEFAULT_LANGUAGE_CEFR`, `LANGUAGE_CODE_MAX`, `displayed_definition`, `LanguageSettings`, `validate_language_settings`, `parse_language`, `LanguageInputError`/`LanguageErrorCode.INVALID_LANGUAGE`); `nfc` em `domain/terms.py` aplicado conforme §6.8 (incluindo `validate_user_sentence` e `validate_attempt_text`). `validate_review_settings` **não muda nesta tarefa** (a separação entra na T-005, junto com o uso).
- **Onde**: `backend/app/domain/{languages,terms,enrichment,practice}.py`; `backend/tests/unit/test_languages_domain.py`, `test_terms_domain.py` (acréscimos).
- **Dependências**: —
- **Critério de aceite**: RN-006, RN-007, RN-004 (padrões), RN-013 (registro com `en` e `ko`).
- **Testes**: unitários — `displayed_definition`: A1/A2 com as duas → pt; B1–C2 → idioma; pt ausente em A1 → idioma; idioma ausente em C1 → pt; nenhuma → `""`; `nfc`: `"사"` → `"사"`; `normalize_term` e `validate_term_text` de jamo e de sílaba pronta dão o mesmo normalizado; acentos decompostos (`"café"`) → `"café"`; frase própria e texto da prática normalizados; `validate_language_settings`: padrões, `cefr` inválido → `invalid_cefr`, limites fora da faixa com os códigos atuais; `parse_language("ko")`, `parse_language("xx")` → `invalid_language`; `LANGUAGES` cobre todo `Language`.
- **Complexidade**: Média.
- **Ajuste na implementação**: `validate_language_settings` reaproveita `EnrichmentInputError` (`invalid_cefr`) e `ReviewInputError` (faixas) para manter os códigos existentes; `LanguageInputError` só carrega `invalid_language`.

#### T-002 — Schema do enriquecimento por idioma

- **O que**: `app/domain/enrichment_schema.py` (§2.4, §2.5, §6.2): `Sense`, `GeneratedSentence`, `BaseEnrichment`, `EnglishEnrichment`, `KoreanConjugations`, `SpeechLevel`, `KoreanEnrichment`, `RESULT_MODELS`, `enrichment_json_schema(language)` (via `simplify_json_schema`), `validate_result(raw, request, language)` (reaproveita `EnrichmentRequest`, `EnrichmentValidationError`, `format_validation_errors` e as checagens de sentidos/ocorrências, importando-as de `domain/enrichment.py` ou movendo-as para cá sem mudar o comportamento), `to_payload`, `pronunciation(payload, language)`, `SensePatch`, `EnrichmentPatch`, `apply_enrichment_patch(payload, patch, language)`, `EnrichmentErrorCode.INVALID_TERM_TYPE` (em `domain/enrichment.py`). O módulo antigo continua em uso até a T-010.
- **Onde**: `backend/app/domain/enrichment_schema.py`, `backend/app/domain/enrichment.py` (só o código novo de erro e, se preciso, extração de funções privadas sem mudar comportamento); `backend/tests/unit/test_enrichment_schema.py`.
- **Dependências**: T-001.
- **Critério de aceite**: §2.4 e §2.5; RN-008, RN-009 (forma de dicionário via `conjugations.dictionary`), RF-013 (sem Hangul), RF-012.
- **Testes**: unitários — inglês válido (com `definition_pt` e `used_form`); `used_form` que não aparece → erro; `used_form` com aspas tipográficas e maiúscula inicial aparece → ok; sem `ipa_us` → obrigatório; coreano válido com conjugações (verbo) e sem (substantivo); verbo sem conjugações → erro; substantivo com conjugações → erro; `dictionary` ≠ forma canônica → erro; `phrasal_verb` → erro; termo `"apple"` no coreano reconhecido → erro; `"apple"` com `recognized: false` → ok; `speech_level` inválido → erro; campo do inglês num coreano (`ipa_us`) → erro (`extra="forbid"`); `enrichment_json_schema` dos dois idiomas sem `$ref`; `to_payload` do coreano com `romanization`, `conjugations`, `speech_level` e sem `recognized`/`example_sentences`; `apply_enrichment_patch`: `definition_pt` em sentido antigo (sem a chave) cria a chave; `pronunciation` grava `ipa_us` no inglês e `romanization` no coreano; 201 caracteres → `too_long`; `definition` vazia → `field_required`; `phrasal_verb` no coreano → `invalid_term_type`; índice inválido → `invalid_sense`.
- **Complexidade**: Alta.
- **Ajuste na implementação**: `_check_senses` de `domain/enrichment.py` passou a receber a lista de `is_common` (sem mudar o comportamento) para ser compartilhada; `_check_occurrence_senses` e `_required_text` são importadas de lá. `EnrichmentErrorCode.INVALID_TERM_TYPE` adicionado.

### 7.3 Fase B — Persistência e perfil

#### T-003 — Migração `0007_languages`, modelos e idioma padrão

- **O que**: `UserLanguage` (§2.2); `language` em `Term` e `PracticeRound` (com `server_default 'en'`), `used_form` em `ExampleSentence`; unicidade e índice novos (§2.3); migração `0007_languages.py` (§2.3, com downgrade); `ensure_default_language` (§3.1) chamado por `create_user` e `seed-dev` (RN-005); nomes de restrição atualizados em `application/terms/update_term.py` e `application/enrichment/process.py` (`_UNIQUE_NORMALIZED`), e `index_elements` de `capture.py`/`bulk_import.py` passando a `["user_id", "language", "normalized_text"]` com `language` explícito no insert (`DEFAULT_LANGUAGE` por enquanto; o idioma ativo entra na T-006). Factories: `make_user_language`, `make_term(language=...)`, `make_practice_round(language=...)`; a fixture `user`/`other_user` cria o inglês ativo.
- **Onde**: `backend/app/adapters/db/models/{user_language,term,practice,example_sentence,__init__}.py`, `backend/migrations/versions/0007_languages.py`, `backend/app/application/auth/create_user.py`, `backend/app/cli/__main__.py`, `backend/app/application/terms/{capture,bulk_import,update_term}.py`, `backend/app/application/enrichment/process.py`, `backend/tests/factories.py`, `backend/tests/api/conftest.py`; `backend/tests/integration/test_languages_schema.py`, `test_migrations.py` (acréscimos), `test_create_user.py` (acréscimos).
- **Dependências**: T-001.
- **Critério de aceite**: RF-016 (dados existentes em inglês, configurações copiadas), RN-001/RN-002 no banco, RN-005; `alembic upgrade head`, `downgrade -1` e autogenerate sem diferença.
- **Testes**: integração — migração com dados: usuário com `user_settings` (C1, 20, 200) → linha `en` ativa com esses valores; usuário sem linha → `B1`, 10, 100; termos e rodadas existentes com `language = 'en'`; o mesmo `normalized_text` em `en` e `ko` do mesmo usuário aceito, repetido no mesmo idioma recusado; segundo `active = true` do mesmo usuário recusado; ativos de usuários diferentes aceitos; CHECK de `language` e de `cefr_level`; excluir o usuário apaga `user_languages`; downgrade apaga termos `ko` e restaura a unicidade antiga; `create_user` cria `en` ativo com `A1`, 10, 100.
- **Complexidade**: Média.
- **Ajuste na implementação**: `create_user` passou a receber o `Clock` e chama `ensure_default_language`; `seed-dev` garante o perfil também de usuário já existente. Em `capture.py`/`bulk_import.py` só o insert recebe `language=DEFAULT_LANGUAGE` (os selects pós-conflito seguem sem filtro de idioma até a T-006). `ActiveLanguageDep` ficou em `api/deps.py`, resolvido por `get_active_language`. Em `profile.py`, erros não chamam `rollback` (a sessão da requisição é descartada).

#### T-004 — Perfil de idiomas na aplicação

- **O que**: `application/languages/{__init__,errors,profile}.py` (§3.1, §5.1): `get_active_language`, `studying_languages`, `language_settings`, `add_language`, `switch_language`; `ActiveLanguageDep` em `api/deps.py` (com `get_active_language` em `core/container.py` ou direto em `deps.py`, seguindo o padrão do projeto). Logs `language_added`, `language_switched`.
- **Onde**: arquivos citados; `backend/tests/integration/test_languages_profile.py`.
- **Dependências**: T-003.
- **Critério de aceite**: RF-002, RF-003, RN-004, RN-005; §5.1.
- **Testes**: integração — `get_active_language` devolve o ativo; sem linha ativa → `RuntimeError`; `add_language(ko, A2)` → linha com A2/10/100, ativa, e `en` inativo; adicionar de novo → `LanguageAlreadyStudied`; `switch_language(en)` → `en` ativo; trocar para idioma fora do perfil → `LanguageNotStudied`; trocar para o já ativo não muda nada; duas trocas concorrentes (duas sessões) terminam com exatamente um ativo; `language_settings` sem linha → padrões; `studying_languages` em ordem de adição.
- **Complexidade**: Média.

### 7.4 Fase C — Configurações, recorte e API de idiomas

#### T-005 — Configurações por idioma e migração `0008`

- **O que**: separar a validação (`validate_review_settings` sem novos/revisões; `validate_settings` sem `cefr_level`); `get_review_settings(db, user_id, language)`; nível do enriquecimento (`claim_next`) e da prática (`submit.py`) via `language_settings` do idioma do termo/rodada (na prática, por enquanto, o idioma dos termos; a rodada com idioma entra na T-008); `settings_view.py` e `PUT /settings` conforme §4.2 (um upsert global + update da linha do idioma, na mesma transação); `language_not_studied` no `ErrorCode`/`_SIMPLE_ERRORS`; migração `0008_language_settings.py`; modelo `UserSettings` sem as colunas; `just gen-client`; tela de configurações com a seção "Idioma: *Nome*" (§2.7) e testes do formulário.
- **Onde**: `backend/app/domain/{enrichment,review}.py`, `backend/app/application/enrichment/{settings,settings_view,process}.py`, `backend/app/application/review/{settings,session}.py`, `backend/app/application/practice/submit.py`, `backend/app/api/v1/{settings,errors}.py`, `backend/app/api/v1/schemas/{settings,terms}.py`, `backend/app/adapters/db/models/user_settings.py`, `backend/migrations/versions/0008_language_settings.py`; `frontend/src/features/settings/*`, `frontend/src/test/handlers.ts`; testes `backend/tests/api/test_settings.py`, `tests/integration/test_migrations.py`, `tests/unit/test_review_domain.py`, `tests/unit/test_enrichment_domain.py`, `frontend/src/features/settings/*.test.tsx`.
- **Dependências**: T-004.
- **Critério de aceite**: RF-007, RN-003 (configurações), critério 6 no backend (mudar o nível vale na próxima leitura); `downgrade -1` recria as colunas com os valores do inglês.
- **Testes**: API — `GET /settings` devolve o bloco do idioma ativo; `PUT` com `language: ko` sem o coreano no perfil → 422 `language_not_studied`; `PUT` atualiza só a linha do idioma enviado (a do outro idioma fica igual) e as globais; códigos de validação atuais preservados (cefr inválido, faixas); integração — `get_review_settings` com limites do idioma e globais; `claim_next` usa o nível do idioma do termo (termo `ko` com `ko` em A1 e `en` em C1 → prompt com A1); migração 0008 ida e volta. Frontend — seção com o nome do idioma, rótulo "Nível em coreano", salvar envia `language`.
- **Ajuste na implementação**: `get_review_settings(db, user_id, language)` junta as globais com a linha do idioma; leituras que só usam retenção e limiares (lista, detalhe, nota, suspensão, sorteio) usam o novo `get_global_review_settings`, sem depender do idioma ativo. `get_session` lê o idioma ativo por enquanto (a T-007 passa o idioma por parâmetro). `language_not_studied` e `invalid_language` (este previsto na T-009) entraram agora no `ErrorCode`, com handler para `LanguageInputError`; a T-009 só acrescenta `language_already_studied`. O nível da avaliação da prática vem do idioma da rodada, ou do primeiro termo sorteado no 1º envio. `update_settings` recebe o idioma e as configurações do idioma; `save_settings` confere o perfil antes de gravar.
- **Complexidade**: Alta.

#### T-006 — Termos, captura e fusão no idioma ativo

- **O que**: `capture_term` e lote com `language = ActiveLanguageDep` (§4.3), `language` em `CaptureResponse`, `BulkPreviewResponse` e `BulkSummaryResponse`; `list_terms` (lista, busca, filtros, contagens) filtrado por idioma ativo; `update_term` com colisão no mesmo idioma; `get_term`/`TermDetailResponse` com `language`; `_find_colliding` e fusão (`merge.py`: alvo precisa ter o mesmo idioma, senão `NoMergeProposal`); `reprocess-failed` no idioma ativo; `just gen-client` e ajuste mínimo do frontend (tipos/MSW).
- **Onde**: `backend/app/application/terms/{capture,bulk_import,list_terms,update_term,get_term,dto}.py`, `backend/app/application/enrichment/{process,merge,reprocess}.py`, `backend/app/api/v1/{terms,enrichment}.py`, `backend/app/api/v1/schemas/{terms,enrichment}.py`; `frontend/src/test/handlers.ts`, `frontend/src/features/terms/test-data.ts`; testes `backend/tests/api/test_terms_{capture,bulk,list,detail}.py`, `test_enrichment_{merge,reprocess}.py`, `tests/integration/test_enrichment_process.py`.
- **Dependências**: T-004.
- **Critério de aceite**: RF-005 (termos), RF-006, RN-001, RN-002; edge cases "mesmo texto em dois idiomas", "captura logo depois de trocar".
- **Testes**: API — com o coreano ativo, `POST /terms` grava `ko` e devolve `language: "ko"`; `ok` capturado em `en` e em `ko` → dois termos; capturar de novo no mesmo idioma → ocorrência nova no existente; lote: prévia acusa "já existe" só no idioma ativo, gravação no idioma ativo; `GET /terms` mostra só o idioma ativo (busca e filtros também); detalhe de termo de outro idioma (do próprio usuário) funciona e traz `language`; `PATCH /terms/{id}` com texto de um termo do outro idioma não colide; fusão com alvo de outro idioma → 409 `no_merge_proposal`; `reprocess-failed` não reenfileira falhas do outro idioma. Integração — `apply_result` não propõe fusão com termo de outro idioma.
- **Complexidade**: Alta.
- **Ajuste na implementação**: `get_term` devolve `language` lido do termo (qualquer idioma do usuário); `update_term` lê `term.language` antes do commit (o rollback expira o objeto); a fusão com alvo de outro idioma levanta `NoMergeProposal` antes da checagem de `MergeStale`; testes novos em `tests/api/test_terms_language.py` e `test_collision_ignores_term_of_other_language`. `get_session` e demais leituras de revisão/prática seguem para as T-007/T-008.

#### T-007 — Revisão por idioma

- **O que**: `get_session(..., language)`, `_candidates(db, user_id, language)`, `day_counters(db, user_id, now, language)` (join `ReviewLog → Card → Term`); `GET /review/session` com `ActiveLanguageDep`; `grade`/`undo` montam a próxima sessão com o idioma do termo do cartão; limites por idioma (`get_review_settings` da T-005).
- **Onde**: `backend/app/application/review/{session,grade,undo}.py`, `backend/app/api/v1/review.py`; testes `backend/tests/api/test_review_{session,grade}.py`, `tests/integration/test_review_counters.py`.
- **Dependências**: T-005.
- **Critério de aceite**: RF-005 (revisão e contadores), RN-003 (limites por idioma), critério 5; edge cases "sessão aberta e troca", "nota vale para o cartão revisado".
- **Testes**: integração — cartões novos e revisões de `ko` não contam no limite de `en` e vice-versa; `day_counters` por idioma. API — sessão só com cartões do idioma ativo; limite de novos do coreano = 2 mostra 2 novos coreanos mesmo com 10 novos ingleses já feitos hoje; nota num cartão `en` com o coreano ativo grava e devolve a próxima sessão do inglês.
- **Complexidade**: Média.
- **Ajuste na implementação**: `grade`/`undo` leem o idioma do termo do cartão com o helper `card_language` (`review/cards.py`); `get_session` recebe `language` por parâmetro; os limites continuam vindo de `get_global_review_settings` na nota (só retenção e limiares), e `get_review_settings(language)` na sessão. Testes novos em `tests/api/test_review_practice_language.py` (cobrem também a T-008).

#### T-008 — Prática por idioma

- **O que**: `eligible_candidates` e `recent_term_ids` filtrados pelo idioma ativo; `create_draw` com `ActiveLanguageDep`; `submit`: no 1º envio, todos os termos do mesmo idioma (senão `PracticeRequestInvalid` → 422 `practice_request_invalid`), `PracticeRound.language` = esse idioma; envio em rodada existente usa `round.language`; nível da avaliação via `language_settings(round language)`; `GET /practice/rounds` só do idioma ativo. O prompt ainda é o v1 (o v2 entra na T-013).
- **Onde**: `backend/app/application/practice/{draw,submit,history}.py`, `backend/app/api/v1/practice.py`; testes `backend/tests/api/test_practice_{draw,submit,history}_api.py`, `tests/integration/test_practice_{draw,submit}.py`.
- **Dependências**: T-005.
- **Critério de aceite**: RF-005 (prática), RF-015 (rodada pertence ao idioma); edge case "rodada em andamento e troca".
- **Testes**: integração — elegíveis e recentes só do idioma; API — sorteio com o coreano ativo só traz termos coreanos; 1º envio com termos de idiomas diferentes → 422; rodada criada com `language = ko`; histórico só do idioma ativo; detalhe de rodada de outro idioma (do próprio usuário) funciona; nível da avaliação é o do idioma (prompt do fake contém o nível do coreano).
- **Complexidade**: Média.
- **Ajuste na implementação**: `eligible_candidates`, `recent_term_ids` e `draw` recebem `language` posicional; o 1º envio com idiomas misturados é recusado em `_drawn_terms` (depois da checagem de elegibilidade) com `PracticeRequestInvalid`; `_create_round` grava `language`; `list_rounds` recebe `language`. O detalhe da rodada segue por id, sem filtro de idioma.

#### T-009 — API de idiomas e contador do seletor

- **O que**: `application/languages/overview.py` (§6.4); `api/v1/languages.py` + `schemas/languages.py` (§4.1); registro no `router.py`; códigos `invalid_language`, `language_already_studied` (§4.6); `just gen-client` e handlers MSW.
- **Onde**: arquivos citados, `backend/app/api/v1/{router,errors}.py`, `backend/app/api/v1/schemas/terms.py` (`ErrorCode`); `frontend/src/test/handlers.ts`; testes `backend/tests/api/test_languages_api.py`.
- **Dependências**: T-004, T-007.
- **Critério de aceite**: RF-001 (dados), RF-002, RF-003 (servidor), RN-004, RN-005, RN-011; critério 4 (servidor: troca vale em outra sessão do mesmo usuário).
- **Testes**: API — 401; `GET` de usuário novo: `active: en`, `studying: [en]`, `available: [ko]`; `POST ko` (cefr ausente → `A1`; `B2` → `B2`) → 201, ativo `ko`, `available: []`; `POST ko` de novo → 409; `POST xx` → 422 `invalid_language`; `POST` com cefr inválido → 422; `PUT /active en` → ativo `en`; `PUT /active` com idioma fora do perfil → 422; troca feita num cliente aparece no `GET` de outro cliente com outra sessão do mesmo usuário; `due_count` igual ao `summary.total` da sessão de cada idioma (vencidos + novos dentro do limite); idioma sem cartões → 0.
- **Complexidade**: Média.
- **Ajuste na implementação**: `overview.py` reutiliza `_candidates` e `day_counters` de `review/session.py` (importados com `_`); `POST /languages` valida o nível com `validate_language_settings` usando as faixas padrão da RN-004; `language_already_studied` entrou no `ErrorCode` e em `_SIMPLE_ERRORS`; handler MSW padrão de `GET /languages` em `handlers.ts`. Testes em `tests/api/test_languages_api.py`.

### 7.5 Fase D — Enriquecimento, exibição e áudio por idioma

#### T-010 — Processamento do enriquecimento por idioma e migração `0009`

- **O que**: prompts `enrich_term_v3.md`, `.en.md`, `.ko.md` (§6.6); `build_prompt(language=...)` com cache por idioma e `PROMPT_VERSION` por idioma; `process.py` conforme §6.3 (schema, validação e payload do `enrichment_schema`, `used_form` gravado); remover de `domain/enrichment.py` as classes substituídas e migrar seus usos (`edit.py` passa a usar o `apply_enrichment_patch` novo com o idioma do termo, mantendo a API de edição atual até a T-011, ou já trocando a API se for mais simples, desde que `gen-client` e o frontend compilem); leitores do payload passam de `definition_en` para `definition` (`application/review/session._senses`, `application/practice/draw.senses_from_payload`, `schemas/enrichment.SenseResponse`, `schemas/review.BackSense`, `schemas/practice.SenseOut`) — por enquanto com a definição no idioma estudado (a exibida entra na T-011); `AiSentenceSource.used_form` e `select_front` (§3.2, RN-008) com `load_card_content` lendo `used_form`; migração `0009_language_payload.py` (§2.3); `just gen-client` e ajuste mecânico do frontend (`definition_en` → `definition`).
- **Onde**: `backend/app/application/enrichment/{prompt,process,edit}.py`, `backend/app/application/enrichment/prompts/enrich_term_v3*.md`, `backend/app/domain/{enrichment,enrichment_schema,review}.py`, `backend/app/application/review/session.py`, `backend/app/application/practice/draw.py`, `backend/app/api/v1/schemas/{enrichment,review,practice}.py`, `backend/migrations/versions/0009_language_payload.py`, `backend/app/adapters/db/models/{term,practice}.py` (sem `server_default`); `frontend/src/features/**` (renome), `frontend/src/test/handlers.ts`; testes `backend/tests/unit/test_enrichment_prompt.py`, `test_review_domain.py`, `tests/integration/test_enrichment_process.py`, `test_migrations.py`, `tests/unit/test_review_card_content.py`.
- **Dependências**: T-002, T-005, T-006.
- **Critério de aceite**: RF-008, RF-013 (estado), RN-008, RN-009, RN-010 (instruções), §2.3 (`0009`); `enrich_term_v2.md` e o prompt antigo removidos se não houver mais uso (o `reenrich-legacy` só lê a versão gravada).
- **Testes**: unitários — prompt do coreano tem a seção do coreano e não a do inglês (e vice-versa); `Language:` na mensagem; arquivo lido uma vez por idioma; `select_front` com `used_form` marca a forma; sem `used_form`, como hoje. Integração (`FakeLLMProvider`) — termo `ko` processado com resposta coreana válida → payload com `romanization`/`conjugations`, frases com `used_form`, `prompt_version = enrich_term.v3.ko`; resposta inglesa num termo `ko` (sem Hangul no termo) → reparo e, sem conserto, `failed`; `recognized: false` → `unrecognized`; nível do prompt é o do idioma do termo; migração 0009: sentido com `definition_en` vira `definition` e volta no downgrade; payload sem sentidos intacto; `terms.language` sem padrão após a 0009 (insert sem idioma falha).
- **Complexidade**: Alta.
- **Nota da implementação (sessão 8)**: a API de edição segue com o campo `ipa` no corpo (a troca por `pronunciation` fica na T-011); o `apply_enrichment_patch` já devolve o erro com `field: "pronunciation"`, e o frontend mapeia os dois nomes. `SensePatchRequest` e `SenseResponse` ganharam `definition` (renomeado) e `definition_pt`. `tests/fakes/llm.py` ganhou `korean_enrichment_response`, e `make_enrichment` o usa para termos `ko`. Os testes de validação e edição de `test_enrichment_domain.py` que já estavam em `test_enrichment_schema.py` foram removidos ou apontados para o módulo novo.

#### T-011 — Exibição e edição por idioma na API

- **O que**: `display_definition` (§6.1) com o nível atual do idioma do termo em: detalhe (`SenseResponse` com `definition`, `definition_pt`, `display_definition`), verso (`BackSense.definition` = exibida), sorteio da prática (`SenseOut.definition` = exibida), sentido da ocorrência no detalhe; payload da API conforme §4.5 (`pronunciation`, `inflections`, `conjugations`, `speech_level`; sai `ipa_us`); cartão com `term.pronunciation` e `term.speech_level` (`TermRefView`); `PATCH .../enrichment` conforme §4.3 (`definition`, `definition_pt`, `pronunciation`, `invalid_term_type`); `just gen-client` e ajuste mínimo do frontend para compilar (a tela nova é a T-016).
- **Onde**: `backend/app/application/terms/{get_term,dto}.py`, `backend/app/application/enrichment/edit.py`, `backend/app/application/review/{session,dto}.py`, `backend/app/application/practice/{draw,dto}.py`, `backend/app/api/v1/schemas/{enrichment,review,practice}.py`, `backend/app/api/v1/{enrichment,errors}.py`; frontend (tipos, MSW, `test-data.ts`); testes `backend/tests/api/test_terms_detail.py`, `test_enrichment_edit.py`, `test_review_session.py`, `test_practice_draw_api.py`.
- **Dependências**: T-010.
- **Critério de aceite**: RF-009, RF-010, RF-011 (romanização só no verso: a frente não recebe pronúncia), RF-012, RN-007; critério 6 (API).
- **Testes**: API — inglês em A2 com `definition_pt` → `display_definition` em pt; em B1 → inglês; termo antigo sem `definition_pt` em A1 → inglês; mudar o nível pelo `PUT /settings` troca a exibida no `GET` seguinte (sem reprocessar); termo coreano: `pronunciation` = romanização, `conjugations` e `speech_level`; inglês: `pronunciation` = IPA, `inflections`; cartão coreano com `term.pronunciation` e `speech_level`, frente sem pronúncia; `PATCH` com `pronunciation` grava `romanization` no coreano; `definition_pt` editada; `phrasal_verb` no coreano → 422 `invalid_term_type`; limites (`too_long` com `max`).
- **Complexidade**: Média.
- **Ajuste na implementação**: `term_senses`/`senses_from_payload` ganharam `level` opcional: a prática exibe a definição pelo nível, mas o prompt de avaliação continua com a definição do idioma estudado (sem `level`). O detalhe ganha `display_definition` e `pronunciation` calculados em `get_term` (nada gravado). Frontend ajustado só para compilar (`pronunciation`, `display_definition`); a tela nova é a T-016. Testes novos em `tests/api/test_language_display.py`.

#### T-012 — Áudio com a voz do idioma

- **O que**: port e adapter (§4.7); `AudioConfig.voices` e `voice_for`; `Settings` com `tts_voice_en`, `tts_voice_ko` (vazio → `None`), sem `tts_voice`/`tts_language_code`; `container.py` (`get_tts_provider`, `get_practice_tts_provider` sem voz); `reconcile.py`, `process.py`, `lookup.py` e todos os chamadores conforme §6.5 (os parâmetros `voice=` passam a vir do idioma do item; remover `audio_config.voice` dos routers); `suggestion_audio.py` com a voz da rodada; `FakeTTSProvider.synthesize(text, voice)`; `.env.example`.
- **Onde**: `backend/app/ports/tts.py`, `backend/app/adapters/tts/google_cloud.py`, `backend/app/domain/audio.py`, `backend/app/application/audio/{process,reconcile,lookup}.py`, `backend/app/application/{review,terms,enrichment,practice}/*` (chamadores), `backend/app/api/v1/*.py`, `backend/app/core/{config,container}.py`, `backend/app/workers/loop.py`, `backend/tests/fakes/tts.py`, `.env.example`; testes `backend/tests/unit/{test_google_cloud_tts,test_config,test_audio_domain}.py`, `tests/integration/test_audio_{reconcile,process,lookup}.py`, `test_practice_suggestion_audio.py`, `tests/api/test_{terms,review}_audio.py`.
- **Dependências**: T-008, T-010.
- **Critério de aceite**: RF-014; edge case "voz do coreano não configurada"; franquia única (sem mudança na trava).
- **Testes**: unitários — adapter envia `languageCode` `ko-KR` para `ko-KR-Chirp3-HD-Achernar` e `en-US` para a voz inglesa; config: padrões, `TTS_VOICE_KO=` → `None`. Integração — reconciliação enfileira termo `ko` com a voz coreana e `en` com a inglesa; mudar a voz do coreano remove só os clips coreanos; voz `ko` `None` → nenhum clip coreano, ingleses normais; `run_synthesis` chama o fake com a voz do clip; `audio_refs` com voz `None` → `failed` sem `clip_id`; versão sugerida de rodada coreana com a voz coreana. API — detalhe de termo coreano com o áudio da voz coreana; cartão idem.
- **Complexidade**: Alta.
- **Ajuste na implementação**: os casos de uso que recebiam `voice: str` (`get_term`, `get_session`, `grade_card`, `undo`, `merge`, `edit`, `reprocess`, `update_term`, `get_round`) recebem `audio_config: AudioConfig` e resolvem a voz com `voice_for` pelo idioma do item; os routers só repassam a config. `ensure_suggestion_audio` ganhou o parâmetro `language`. `ClaimedAudio` ganhou `voice` (o worker sintetiza com a voz do clip). Voz `None` na sugestão devolve `failed` sem clip.

### 7.6 Fase E — Prática por idioma e isolamento

#### T-013 — Avaliação da prática por idioma

- **O que**: prompts `evaluate_sentence_v2.md`, `.en.md`, `.ko.md` (§6.7); `build_evaluation_prompt(language, ...)` com `Language:` na mensagem e versão por idioma; `evaluate.py`/`submit.py` passam o idioma da rodada; remover o v1 se não houver mais uso.
- **Onde**: `backend/app/application/practice/{prompt,evaluate,submit}.py`, `backend/app/application/practice/prompts/evaluate_sentence_v2*.md`; testes `backend/tests/unit/test_practice_prompt.py`, `tests/integration/test_practice_evaluate.py`.
- **Dependências**: T-008.
- **Critério de aceite**: RF-015, RN-012 (instruções).
- **Testes**: unitários — prompt do coreano com a regra do Hangul e sem a do inglês; idioma e nível na mensagem; arquivo lido uma vez por idioma. Integração — envio numa rodada coreana chama o fake com o system prompt do coreano.
- **Complexidade**: Média.

- **Ajuste na implementação (sessão 11)**: `evaluate.py` não mudou (recebe o prompt pronto). `PROMPT_VERSION` virou `prompt_version(language)`; `system_prompt(language)` concatena `evaluate_sentence_v2.md` (com `{language_name}`) e a seção do idioma. O v1 foi removido; `tests/factories.py` e o teste de envio usam `evaluate_sentence.v2.en`. A regra "texto misto" do base cita o idioma estudado.

#### T-014 — Suíte de isolamento entre usuários

- **O que**: `tests/api/test_isolation.py` (§6.9); corrigir qualquer rota que vaze (não esperado: `ownership.py` e os filtros por `user_id` já existem).
- **Onde**: `backend/tests/api/test_isolation.py`, `backend/tests/api/conftest.py` (fixture dos dados do outro usuário), e a rota corrigida, se houver.
- **Dependências**: T-009, T-011, T-012, T-013.
- **Critério de aceite**: RF-017, critério 8.
- **Testes**: os da §6.9 (API), incluindo o teste de cobertura das rotas com parâmetro de caminho.
- **Complexidade**: Média.

- **Ajuste na implementação (sessão 11)**: probes em `PROBES` (dados puros). `POST /terms/{id}/merge` com o termo do outro como absorvido aceita 404 ou 409 (`no_merge_proposal`, como no teste existente); envio da prática com `term_ids` do outro devolve 409 `practice_terms_unavailable`. O instantâneo compara todas as linhas das tabelas de dados antes e depois.

### 7.7 Fase F — Frontend

#### T-015 — Seletor de idioma, bandeiras e adicionar idioma

- **O que**: `pnpm add country-flag-icons` (versão exata); `features/languages/{languages.ts,Flag.tsx,useLanguages.ts,LanguageSwitcher.tsx,AddLanguageDialog.tsx}` (§3.3); seletor no `AppShell`; aviso "Salvo em *Nome*." em `CaptureForm` e `BulkImport`; mensagens de erro (§2.7) em `features/terms/error-messages.ts`.
- **Onde**: arquivos citados; `frontend/src/test/handlers.ts`; testes `frontend/src/features/languages/*.test.tsx`, `features/terms/CaptureForm.test.tsx`, `components/layout/AppShell.test.tsx` (se existir; senão no teste do seletor).
- **Dependências**: T-009, T-006.
- **Critério de aceite**: RF-001 a RF-004, RN-011 (exibição), edge cases "captura logo depois de trocar" e "idioma ativo sem cartões" (sem contador).
- **Testes**: Vitest + MSW — o cabeçalho mostra bandeira e nome do ativo; o menu lista os idiomas com contador e sem contador quando 0; escolher outro chama `PUT /languages/active` e refaz as queries; no detalhe de um termo, trocar navega para `/terms`; "Estudar outro idioma" só aparece com `available` não vazio; o diálogo envia `{language, cefr_level: "A1"}` por padrão e mostra o erro 409; captura com resposta `language` diferente do ativo mostra "Salvo em Coreano."; igual, não mostra.
- **Complexidade**: Alta.

> **Ajuste na implementação (T-015):** o menu do seletor é um disclosure simples (`role="menu"`, fecha com Escape e clique fora) e o diálogo usa `AlertDialog` com `<select>` nativos para idioma e nível, pois o projeto não tem componentes de menu/diálogo de formulário; `useLanguages.ts` também exporta `languagesQueryOptions`. O aviso "Salvo em *Nome*." usa `savedInNotice` (`languages.ts`) e vale também para o resumo da importação em lote; `country-flag-icons` fixado em 1.6.20. A mensagem `language_already_studied` entrou em `error-messages.ts`; `invalid_term_type` fica para a T-016.

> **Ajuste na implementação (T-015, correções da revisão):** a rota `/practice` renderiza `PracticeRoute`, que remonta a `PracticeScreen` (chave = idioma ativo) para sortear de novo ao trocar de idioma, pois o sorteio é uma mutation feita no mount. Também foi corrigido o backend deixado quebrado pelo HEAD: `voice=audio_config.voice` virou `audio_config=audio_config` em `api/v1/{terms,enrichment,review,practice}.py` e em `application/{enrichment/edit,merge,reprocess,review/grade,undo,terms/update_term}.py` (`AudioConfig` só tem `voices`), com os testes de integração ajustados, num commit próprio antes deste.

#### T-016 — Detalhe, verso, prática e edição por idioma

- **O que**: `EnrichmentView` (`display_definition`, pronúncia com rótulo do idioma, `EnglishFields` com flexões, `KoreanFields` com conjugações e nível de fala); `CardBack` (definição exibida, pronúncia, nível de fala); `DrawnTerms` e `OccurrenceItem` (definição exibida); `EnrichmentEditForm` (duas definições por sentido com os rótulos da §2.7, pronúncia com o rótulo do idioma); `EnrichmentNotices` (RF-013 com o nome do idioma do termo, minúsculo); labels em `features/enrichment/labels.ts`/`languages.ts`; `error-messages.ts` (`definition`, `definition_pt`, `pronunciation`, `invalid_term_type`).
- **Onde**: `frontend/src/features/enrichment/*`, `features/review/CardBack.tsx`, `features/practice/DrawnTerms.tsx`, `features/terms/{OccurrenceItem.tsx,error-messages.ts}`, `features/languages/languages.ts`, `test-data.ts`; testes correspondentes.
- **Dependências**: T-011, T-015.
- **Critério de aceite**: RF-009 a RF-013; critério 6 (tela).
- **Testes**: Vitest — detalhe inglês mostra "Pronúncia (IPA)" e as formas; coreano mostra "Romanização", as quatro conjugações e o nível de fala; sem conjugações, a seção some; verso coreano com romanização e nível de fala; edição envia `definition`, `definition_pt` e `pronunciation` alterados; termo `unrecognized` em coreano mostra a mensagem com "coreano".
- **Complexidade**: Alta.

> Nota (sessão 13): `EnglishFields`/`KoreanFields` ficam dentro de `EnrichmentView.tsx`; rótulos em `features/languages/languages.ts` (não em `labels.ts`). O verso (`CardBack`) mostra a pronúncia sem rótulo, porque o cartão da API não traz o idioma; `DrawnTerms` não mudou (a API já devolve `definition` exibida). `EnrichmentEditForm` recebe `language`; a definição em português aparece em todos os idiomas (FRD §5.1) e o tipo "phrasal verb" some das opções no coreano.

> **Ajuste depois do lote (2026-12-10):** o cartão da sessão de revisão passou a trazer `term.language`, e o verso mostra a pronúncia com o rótulo do idioma ("Pronúncia (IPA)" ou "Romanização"), como pede o RF-010. `languageName` usa um nome local ("Coreano") enquanto `/languages` não carregou, em vez do código.

#### T-017 — Formulários seguros para o teclado coreano

- **O que**: `lib/ime.ts` (§6.10); `onKeyDown={preventImeEnter}` em todos os `<form>` da §3.3; contadores de caracteres com `textLength` (prática e onde houver contador).
- **Onde**: `frontend/src/lib/ime.ts` e os formulários; `frontend/src/lib/ime.test.ts`; acréscimos nos testes de `CaptureForm` e `AttemptForm`.
- **Dependências**: T-015, T-016.
- **Critério de aceite**: edge cases "sílaba em composição ao enviar" e "jamo e sílaba pronta" (contagem); critério 7 (parte automatizável).
- **Testes**: Vitest — `keyDown` Enter com `isComposing: true` (via `fireEvent.keyDown(input, { key: "Enter", isComposing: true })`) não envia; com `keyCode: 229` não envia; Enter normal envia; contador de `"사"` mostra 1.
- **Complexidade**: Média.

> **Ajuste na implementação (T-017, sessão 14; registrado depois):** o teste é `lib/ime.test.tsx` (renderiza JSX) e cobre o Enter dos formulários no lugar de um caso no `CaptureForm.test.tsx`; os testes conferem o retorno de `fireEvent.keyDown` (falso quando houve `preventDefault`), porque o jsdom não envia o formulário num keydown sintético. `event.keyCode` leva `eslint-disable` de `no-deprecated` (exigido pela §6.10). A busca do `TermListToolbar` não é `<form>` e ficou sem o handler; o contador de interesses das configurações conta itens, não caracteres.

### 7.8 Fase G — Validação, documentação e produção

#### T-018 — Prompt do coreano avaliado pela usuária (manual; critério 2)

- **O que**: com o usuário: (1) ele informa de 5 a 10 palavras que a usuária do coreano já estudou (mistura de substantivo, verbo, adjetivo e uma expressão, se houver); (2) um script descartável no scratchpad (não versionado) usa `build_prompt`, `GeminiProvider` e `validate_result` do próprio código, com a chave local, para gerar o enriquecimento de cada palavra **sem gravar no banco**, e monta uma página HTML/Markdown legível (definições, romanização, conjugações, nível de fala, frases com tradução e forma usada, confusões); custo registrado (centavos); (3) o usuário repassa à usuária e traz o feedback; (4) os ajustes vão para `enrich_term_v3.ko.md` (e para a base, se forem gerais), com nova rodada de amostras se mudarem muito; (5) commit dos prompts com aprovação.
- **Onde**: `backend/app/application/enrichment/prompts/enrich_term_v3*.md`; nota do resultado na T-018 deste blueprint.
- **Dependências**: T-010 (e idealmente o lote autônomo completo).
- **Critério de aceite**: critério 2 do FRD; os ajustes pedidos registrados.
- **Testes**: os da T-010 continuam verdes após a mudança do prompt.
- **Complexidade**: Média.

> **Resultado (2026-12-10):** em vez do script descartável, o usuário capturou 4 termos no app local (`안녕하세요`, `남자친구`, `친구`, `친절`) e mostrou o resultado à usuária do coreano, que aprovou; nenhum ajuste no prompt. Conferência: definições em coreano e em pt-BR, romanização, nível de fala (`polite` em `안녕하세요`), frases com tradução e `used_form` correto, inclusive conjugado (`친절해요`, `친절해서`); `Hello` com o coreano ativo ficou como não reconhecido. Pontos menores a acompanhar no uso: uma confusão fraca (`친구나`, a palavra com partícula), um segundo sentido forçado em `친절` e `안녕하세요` classificado como `word`, não expressão. Custo ~US$ 0,0015 por termo.

#### T-019 — Documentação, ADRs e PR (manual)

- **O que**: `docs/adr/0019-study-languages-as-courses.md` (contexto: o app supunha inglês; decisão: idioma como curso, `user_languages`, idioma no termo e na rodada, campos específicos no payload, prompts e voz por idioma, migração não compatível e rollback com downgrade; consequências: idioma novo = registro + prompt + voz + componente de campos; futuras funcionalidades consideram o idioma do termo); atualizar `0015` (prompt por idioma, versões v3/v2) e `0017` (voz por idioma, `TTS_VOICE_EN`/`TTS_VOICE_KO`, Achernar), `docs/adr/README.md`; `docs/project-overview.md` (§3.4); `docs/delivery-plan.md`; `AGENTS.md` (descrição do projeto e linha do ADR 0019); `deploy/README.md` (variáveis e rollback); FRD 1.1; abrir o PR com aprovação do usuário (título e corpo sem atribuição de IA).
- **Onde**: arquivos citados.
- **Dependências**: T-017, T-018.
- **Critério de aceite**: FRD §9 (visão e funcionalidades futuras registradas), §3.4 completa.
- **Testes**: —
- **Complexidade**: Média.

#### T-020 — Produção e feedback (operacional, com o usuário)

- **O que**: ajuste do `.env` da VPS (§7.1); merge e deploy; validar os critérios 1 e 3 a 8 em produção (inclusive o 7 no celular Android); acompanhar alguns dias de uso da usuária do coreano (critério 9); registrar o feedback e corrigir o que couber no escopo num PR curto; marcar a F-21 como concluída no plano de entregas.
- **Dependências**: T-019.
- **Critério de aceite**: critérios 1, 3 a 9.
- **Resultado (2026-12-15)**: concluída. Critérios 1, 3 e 4 conferidos em produção; 5, 6 e 8 cobertos pelos testes automatizados; critério 9 com o feedback registrado no FRD §12 e corrigido no PR #34 (prompt v4, formas por nível de fala, `reenrich-legacy --language ko` rodado depois do deploy); critério 7 sem teste dedicado, sem problema relatado no uso da usuária.

### 7.9 Grafo de dependências

```
T-001 ─┬─ T-002 ────────────────────────────┐
       └─ T-003 ── T-004 ─┬─ T-005 ─┬─ T-007 ─ T-009 ─┐
                          │         └─ T-008 ─┬─ T-013 │
                          └─ T-006 ───────────┼────────┼─ T-010 ─ T-011 ─┐
                                              └─ T-012 (T-008, T-010)    │
T-009, T-011, T-012, T-013 ── T-014                                      │
T-006, T-009 ── T-015 ── T-016 (T-011) ── T-017 ── T-019 ── T-020        │
T-010 ── T-018 ── T-019                                                  ┘
```

## 8. Matriz de Rastreabilidade

### 8.1 Requisitos → tarefas

| Requisito | Tarefas |
|---|---|
| RF-001 | T-009, T-015 |
| RF-002 | T-004, T-009, T-015 |
| RF-003 | T-004, T-009, T-015 |
| RF-004 | T-015 |
| RF-005 | T-006, T-007, T-008, T-009 |
| RF-006 | T-003, T-006, T-015 |
| RF-007 | T-005 |
| RF-008 | T-005, T-010 |
| RF-009 | T-001, T-002, T-010, T-011, T-016 |
| RF-010 | T-002, T-011, T-016 |
| RF-011 | T-011, T-016 |
| RF-012 | T-002, T-011, T-016 |
| RF-013 | T-002, T-010, T-016 |
| RF-014 | T-012 |
| RF-015 | T-008, T-013 |
| RF-016 | T-003 (migração), T-005 (0008), T-010 (0009), T-020 |
| RF-017 | T-014 |
| RN-001 | T-003, T-006 |
| RN-002 | T-003, T-006, T-010 |
| RN-003 | T-005, T-007 |
| RN-004 | T-001, T-004, T-009 |
| RN-005 | T-003, T-004 |
| RN-006 | T-001, T-017 (contagem) |
| RN-007 | T-001, T-011, T-016 |
| RN-008 | T-002, T-010 |
| RN-009 | T-002, T-010 (prompt), T-018 |
| RN-010 | T-010 (prompt), T-018 |
| RN-011 | T-009, T-015 |
| RN-012 | T-013 |
| RN-013 | T-001, T-002, T-010, T-012, T-013, T-015, T-019 |
| Critério 1 | T-003, T-020 |
| Critério 2 | T-018 |
| Critérios 3–8 | T-001 a T-017 (automatizado), T-020 (produção) |
| Critério 9 | T-020 |
| FRD §9 (overview, ADR) | T-019 |

### 8.2 Edge cases → tratamento

| Cenário (FRD §7) | Tratamento | Tarefa |
|---|---|---|
| Termo em inglês com o coreano ativo | Prompt (`recognized: false`) + validação "sem Hangul"; mensagem da RF-013 | T-002, T-010, T-016 |
| Mesmo texto em dois idiomas | Unicidade por idioma | T-003, T-006 |
| Idioma trocado em outro aparelho com tela aberta | Tela fica até navegar/recarregar; ações usam o idioma do item | T-007, T-008, T-015 |
| Captura logo depois da troca em outro aparelho | Idioma ativo no servidor; `language` na resposta; "Salvo em *Nome*." | T-006, T-015 |
| Sessão de revisão aberta e troca | `invalidateQueries`; notas gravadas | T-007, T-015 |
| Rodada em andamento e troca | Tela recarregada; rodadas enviadas no idioma delas | T-008, T-015 |
| Termo antigo sem `definition_pt` em A1/A2 | `displayed_definition` usa a outra | T-001, T-011 |
| `used_form` ausente do texto | Resposta inválida → correção/falha da E2 | T-002, T-010 |
| Sílaba em composição ao enviar | `preventImeEnter`; estado controlado completo | T-017 |
| Jamo depois de sílaba pronta | NFC → mesmo normalizado; "já existe" | T-001, T-006 |
| Prática romanizada no coreano | Prompt v2 do coreano | T-013 |
| Idioma ativo sem cartões | Telas vazias atuais; seletor sem número | T-009, T-015 |
| Voz do coreano não configurada | Sem enfileirar; lookup `failed`; inglês normal | T-012 |

### 8.3 Autovalidação (Fase 4)

- **Rastreabilidade**: todo RF, RN e critério de aceite tem tarefa (§8.1); todo edge case tem tratamento (§8.2).
- **Modelos**: campos da §5 do FRD — base (§2.4), inglês (§2.4), coreano (romanização, conjugações com as quatro formas, nível de fala) (§2.4), idioma em estudo (§2.2, §4.1), configurações por idioma (§2.2, §4.2); estados da §6.1 (§5.1).
- **Lógica**: §6.1 segue a RN-007 (nível atual, sem reprocessar, fallback); §6.2 substitui a validação por flexões pela forma usada (RN-008) e cobre a RN-009 pela conjugação de dicionário; §6.4 usa a mesma `plan_session` da revisão (RN-011); limite de custo e franquia continuam globais (RN-003).
- **Dependências**: sem ciclos; toda sessão depende só de sessões anteriores (T-012 depende de T-008 e T-010, sessões 6 e 8, e está na 10; T-014 depende de T-009, T-011, T-012, T-013 e está na 11, junto com a T-013).
- **Testes**: toda tarefa de código tem testes no nível adequado; T-018 a T-020 são manuais/operacionais.
- **Sessões**: T-001 a T-017 em exatamente uma sessão autônoma cada; no máximo uma tarefa Alta por sessão (sessões 2, 4, 5, 8, 10, 12, 13 têm só a Alta).
- **Esquecidos, cobertos**: migrações (3), `.env.example`, `deploy/README.md`, factories e fixtures, MSW, `gen-client`, CLI (`create-user`, `seed-dev`), nomes de restrição citados no código, logs sem texto, ADRs, overview, plano de entregas, AGENTS.

## 9. Riscos e Pontos de Atenção

| Risco | Mitigação |
|---|---|
| Migração não compatível: rollback exige `alembic downgrade 0006`, que apaga os dados do coreano | Escolha do usuário (opção A); registrado no ADR 0019 e no runbook; janela de risco real só até o primeiro termo coreano |
| Qualidade do enriquecimento em coreano (`gemini-3.5-flash-lite`) | T-018 com a usuária antes do PR; reparo automático pela validação; se a qualidade não bastar, testar `LLM_THINKING_LEVEL` maior só para o coreano (fora do escopo, decidir com o usuário) |
| `used_form` copiado com diferença mínima (espaço, pontuação) gera reparos e custo | Comparação com NFC, aspas unificadas e `casefold`; acompanhar `enrich_term_repair` em `provider_call_logs` na T-020 |
| IA traduz termo inglês para coreano em vez de devolver `unrecognized` | Validação "sem Hangul" (§6.2) |
| Comportamento do teclado coreano do Android (Gboard, Samsung) diferente do esperado | Checagem manual da sessão 14 e critério 7 na T-020; o `preventImeEnter` é conservador |
| Nome de voz inválido pausa toda a fila de áudio (erro de configuração da E4) | Erro do operador, logado; padrões no código são válidos (§1.3) |
| Termos antigos não renormalizados em NFC | Inglês praticamente ASCII; a captura nova normaliza; renormalizar exigiria tratar colisões (fora do escopo) |
| Regra "to " da normalização é do inglês e vale para todos os idiomas | Não afeta Hangul; idioma novo com a palavra "to" no início precisa rever (registrado para o próximo idioma) |
| Sessões que mudam a API quebram o frontend (`gen-client`) | Cada uma ajusta o frontend para compilar; telas novas só nas sessões 12–14 |
| Consumo do limite de uso no workflow (14 sessões autônomas) | Dois lotes (§7.1); comparar com a linha de base da E5 (Sonnet no implementador) |

## 10. Fora do Escopo Técnico

- Tudo da §8 do FRD: importadores específicos, detecção automática do idioma (I-07), remover idioma do perfil, idioma nativo configurável, ensino do Hangul, hanja, romanização na frente do cartão ou como resposta, escala TOPIK, partículas como campo, reprocessar termos antigos para gerar `definition_pt`, idiomas além de `en` e `ko`.
- Renormalizar em NFC os textos já gravados.
- Remoção das colunas de `user_settings` e do padrão de idioma de forma compatível (escolhida a migração direta, §1.2).
- Tela de administração de idiomas (idioma novo = código e configuração, RN-013).
- Limite de custo de IA por idioma (RN-003: é global).

## 11. Ajustes do feedback (critério 9, branch `feat/F-21-korean-feedback`)

Decisões no FRD §12. Um PR curto, sem migração.

### 11.1 Prompt `enrich_term_v4` (`application/enrichment/prompts/`)

Os três arquivos passam a `v4` (as regras de português mudam a base, que vale para os dois idiomas): `prompt_version` = `enrich_term.v4.{language}`.

- **Base** (`enrich_term_v4.md`): seção nova sobre o português: pt-BR como se fala no Brasil, traduzindo o sentido e não a estrutura do original (sem artigo antes do possessivo: "Minha família"); `translation_pt` lista os equivalentes comuns separados por vírgula quando o sentido cobre mais de uma palavra em português (`ciúme, inveja`); a tradução de cada frase mantém quem faz o quê; palavra sem gênero no original não ganha gênero inventado na tradução do sentido.
- **Coreano** (`enrich_term_v4.ko.md`): o coreano omite o sujeito, então cada frase deixa claro quem faz o quê (sujeito explícito, como 저는/제가, quando a omissão deixaria a frase ambígua) e a tradução usa esse sujeito; `speech_forms` no lugar de `conjugations` (§11.2).
- **Inglês** (`enrich_term_v4.en.md`): igual ao v3.

### 11.2 Schema (`domain/enrichment_schema.py`)

`KoreanConjugations` e `conjugations` saem; entra `speech_forms: KoreanSpeechForms | None`:

| Campo | Tipo | Regra |
|---|---|---|
| `informal`, `polite`, `formal` | texto 1–50 | Presente em 해체, 해요체 e 합니다체; numa expressão, o equivalente de cada nível |
| `informal_past`, `polite_past`, `formal_past` | texto 1–50 ou nulo | Só verbos e adjetivos |

Validação cruzada (substitui a das conjugações, §6.2):

```
precisa = algum sentido com part_of_speech em {"verb", "adjective"}
precisa e speech_forms nulo → "speech_forms is required for verbs and adjectives"
precisa e algum *_past nulo → "speech_forms needs the past forms for verbs and adjectives"
precisa e canonical_form não termina em 다 → "canonical_form of a verb or adjective is the dictionary form ending in 다"
não precisa e speech_forms presente:
    todos os sentidos são "noun" → "speech_forms must be absent for nouns"
    algum *_past presente → "speech_forms past forms are only for verbs and adjectives"
    canonical_form (normalize_term) fora de {informal, polite, formal} → "speech_forms of an expression must include canonical_form as one of its levels"
```

Payload gravado: `speech_forms` no lugar de `conjugations`. Payloads antigos com `conjugations` ficam como estão (a chave é ignorada na leitura) até o reprocessamento.

### 11.3 API

- `EnrichmentPayloadResponse`: `conjugations` sai; entra `speech_forms: SpeechFormsResponse | None` (os seis campos; passados opcionais).
- Cartão (`ReviewTermRef` / `TermRefView`): `speech_forms: SpeechFormsBrief | None` com `informal`, `polite`, `formal` (lidos do payload; nulo se faltar algum).
- `just gen-client`.

### 11.4 Frontend

- `languages.ts`: `CONJUGATION_LABELS` sai; entra `SPEECH_FORM_LABELS` (`informal`: "Informal (해)", `polite`: "Polido (해요)", `formal`: "Formal (합니다)").
- `CardBack`: linha com as três formas do presente e os rótulos, logo abaixo da romanização.
- `EnrichmentView` (`KoreanFields`): tabela "Formas por nível de fala", linhas informal / polido / formal, colunas presente e (se houver) passado.

### 11.5 Testes

- Unitários (`test_enrichment_schema.py`): verbo com as seis formas → ok; verbo sem passado → erro; verbo sem `speech_forms` → erro; forma canônica de verbo sem 다 → erro; expressão com três formas, uma igual ao termo → ok; expressão com passado → erro; expressão sem o termo entre as formas → erro; substantivo sem `speech_forms` → ok; substantivo com formas de cópula (질투예요) → erro; `conjugations` → erro (`extra="forbid"`). `test_enrichment_prompt.py`: versão `v4`, regras novas presentes.
- API: detalhe com `speech_forms`; payload antigo com `conjugations` → `speech_forms` nulo sem erro; cartão com as formas do presente.
- Frontend: verso com a linha das formas; detalhe com a tabela (com e sem passado).

### 11.6 Avaliação e produção

- Antes do PR, com a chave local do Gemini: 소중하다, 질투, 동생 e uma expressão (감사합니다) mais 2 termos da usuária; o usuário e a usuária do coreano aprovam traduções e formas. Conferir 2 termos em inglês (regras de português na base).
- Depois do deploy: `reenrich-legacy --language ko` (`--dry-run` antes; runbook §8.1). O comando ganhou `--language`: enfileira só os termos do idioma fora da versão atual do prompt (`terms.language` e `prompt_version` no filtro), sem edições manuais; sem o parâmetro, o comportamento da E3 (v1) não muda. Termos editados, se houver, pelo botão Reprocessar.
