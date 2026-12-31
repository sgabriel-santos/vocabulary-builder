# Plano de Entregas — Vocabulary Builder

> Detalha a Fase 0 e a Fase 1 (MVP, concluído em 2026-12-23) do roadmap (`project-overview.md`, seção 14) em entregas incrementais, e os ciclos seguintes.
> Cada entrega é uma **fatia vertical** (banco → API → interface), **utilizável sozinha** e **termina em deploy de produção**.
> Questões em aberto referenciadas como `qN` correspondem à seção 15 do overview.

## Decisões deste plano

- **Deploy desde a E0.** A primeira entrega já vai para um ambiente público com HTTPS e autenticação. Consequência: hospedagem (q3) e autenticação (q2) passam a ser decisões de scaffolding.
- **Hospedagem (q3, resolvida):** VPS (Hostinger KVM 2, Brasil) com Docker Compose e Caddy; frontend e API na mesma origem; Postgres em container no VPS com backup diário criptografado em storage externo (implementado na E1, quando passam a existir dados reais). Ver [ADR 0001](adr/0001-hosting-vps-compose-caddy.md) e [ADR 0002](adr/0002-postgres-on-vps-with-offsite-backup.md).
- **Autenticação (q2, resolvida):** e-mail + senha com sessão server-side em cookie `HttpOnly`. Ver [ADR 0003](adr/0003-auth-password-server-side-sessions.md).
- **Scaffolding completo:** [`scaffolding-specification.md`](scaffolding-specification.md).
- **Infraestrutura entra só quando necessária:** backup externo na E1, fila no Postgres e worker na E2 ([ADR 0014](adr/0014-postgres-queue-and-worker-service.md)), armazenamento de áudio na E4 (volume na VPS, [ADR 0018](adr/0018-audio-storage-vps-volume.md); object storage só quando houver arquivos grandes).
- **Ordem:** captura → enriquecimento → revisão (a IA vem antes da revisão).

## Visão geral

| Entrega | Valor para o usuário | Infraestrutura nova | Decisões necessárias |
|---|---|---|---|
| E0 | (nenhum, só risco reduzido) | Deploy, CI/CD, autenticação, Postgres | q2, q3 (resolvidas) |
| E1 | Para de perder palavras | Backup externo | — |
| E2 | Termos explicados automaticamente | Fila, worker, LLM | q4, q5 |
| E3 | Hábito diário de revisão | FSRS | q10 |
| E4 | Ouvir termos e frases | Volume de áudio na VPS, TTS | provedor TTS, storage (resolvidas no blueprint; q7 resolvida) |
| E5 | Usar os termos em frases próprias | Gravação de áudio do usuário | N, critério do sorteio (no FRD) |
| F-21 | Estudar outros idiomas (coreano primeiro), cada um como um curso | Voz coreana no TTS (mesma franquia) | Modelagem por idioma, voz, migração (no blueprint) |
| F-08 | Exercícios que acompanham a memória (múltipla escolha, escuta, lacuna) | — (material na fila do worker) | q9 (resolvida no FRD) |
| Repaginação | Identidade própria, telas melhores e progresso visível (ofensiva, meta do dia) | — (tabela de dias estudados) | Nome, identidade, escopo da F-12 inicial (no FRD) |

O **critério de pronto do MVP** (seção 14) foi atingido, e o MVP foi encerrado em 2026-12-23.

> **Mudança de 2026-12-23:** a E6 (descoberta de palavras, F-16, e modelo do aprendiz inicial, F-19) saiu do plano e virou a ideia [I-14](ideas.md#i-14--descoberta-de-palavras-frequentes). A exportação (F-14) foi removida do escopo. Motivo: com o uso, o usuário prefere adicionar palavras que encontrou em contexto ou que quis dizer. Menções à E6 nas notas abaixo são históricas.

---

## E0 — Esqueleto no ar (walking skeleton)

**Status:** ✅ concluída (registro na S5 do [`scaffolding-blueprint.md`](scaffolding-blueprint.md#74-registro-de-sessões)).

**Objetivo:** aplicação vazia rodando em produção, com todo o caminho do código até o deploy funcionando.

**Escopo:**
- Monorepo `backend/` + `frontend/`.
- Backend FastAPI com estrutura em camadas (seção 8.2), `GET /health`, configuração via `.env`, logs estruturados, Alembic com a migração inicial (`users`, `sessions`).
- Frontend Vite + React + TS, roteamento, layout base, PWA mínima instalável, client gerado do OpenAPI, tela que consome `/health`.
- Autenticação simples (login/logout + rota protegida): e-mail + senha, sessão server-side em cookie.
- Qualidade: Ruff, mypy, pytest, ESLint, Prettier, Vitest, com um teste de exemplo em cada lado.
- `compose.yaml` local apenas com Postgres.
- CI (lint + testes a cada push) e CD (deploy automático na `main` com smoke test; rollback manual com um comando).
- Produção com HTTPS (VPS + Caddy), Postgres em container e segredos fora do repositório.
- Detalhes: [`scaffolding-specification.md`](scaffolding-specification.md).

**Fora do escopo:** qualquer `F-xx`, fila, worker, storage de arquivos, backup externo (E1), rollback automático.

**Decisões necessárias:** q2 (autenticação) e q3 (hospedagem), ambas resolvidas no `scaffolding-brainstorm` (ADRs 0001–0003).

**Pronto quando:** a URL pública abre no celular, a PWA instala, o login funciona e o status do backend aparece; um merge na `main` publica automaticamente e um deploy com falha pode ser revertido com `just deploy-rollback <sha>`.

---

## E1 — Captura e lista de termos

**Status:** ✅ concluída em 2026-12-02 (PRs #10 e #13; backup validado em produção antes da importação da lista real, blueprint T-016 e T-018).

**Objetivo:** substituir as anotações manuais, guardando termos com contexto mesmo sem IA.

**Escopo:**
- F-01: captura individual (`term`, `context_sentence`, `source_url`, `source_timestamp`, `notes`).
- F-01: importação em lote (um termo por linha, formato opcional `termo | frase`).
- F-01: deduplicação por `normalized_text`; termo existente recebe nova `Occurrence`.
- F-13 básico: lista com busca e ordenação; detalhe com ocorrências; edição e exclusão.
- Modelo: `Term`, `Occurrence` (e opcionalmente `Tag`). Termos nascem com `status = pending`.
- Infra: backup diário criptografado em storage externo (`deploy/backup.sh`, systemd timer, `age` + `rclone`, ping de monitoramento), conforme spec §11.7 e ADR 0002.

**Fora do escopo:** enriquecimento, cartões, filtros por estado/CEFR.

**Decisões necessárias:** nenhuma bloqueante.

**Pronto quando:** o backup diário chega ao storage externo e um restore de teste funciona (**antes** de importar a lista real); a lista atual do usuário é importada sem duplicatas; capturar um termo pelo celular leva poucos segundos.

---

## E2 — Enriquecimento por IA

**Status:** ✅ concluída em 2026-12-05 (PR #17; validada em produção com o backlog da E1, blueprint T-021: ~400 termos processados, 3,7% precisaram da chamada de correção, custo de ~US$ 0,0016 por chamada).

**Objetivo:** cada termo ganha automaticamente significado no contexto, IPA, registro, colocações, confusões comuns e frases de exemplo.

**Escopo:**
- F-02: enriquecimento assíncrono com saída estruturada validada por Pydantic (schema da seção 11.2); retry, status `failed`, reprocessamento manual.
- F-03: 3 a 5 frases de exemplo por termo.
- Fila + worker; port `LLMProvider` com adapter real e fake; prompts versionados em arquivo; `ProviderCallLog`.
- Interface: status "processando…" na lista; enriquecimento no detalhe; edição manual dos campos.
- Modelo: `TermEnrichment`, `ExampleSentence`, `Job` (se a fila não rastrear jobs), `ProviderCallLog`.
- Limite diário de chamadas de IA.

**Fora do escopo:** TTS, imagens, ajuste ao nível via modelo do aprendiz (nível fixo em configurações até a E6).

**Decisões necessárias:** q4 (fila), q5 (provedor/modelo de LLM).

**Pronto quando:** os termos da E1 ficam enriquecidos sem espera na tela e o custo por termo é visível no log.

---

## E3 — Revisão com repetição espaçada

**Status:** ✅ concluída em 2026-12-08 (PRs #20 e #21; validada em produção, T-018 do [blueprint](spaced-repetition/blueprint-spaced-repetition.md): 402 termos com cartão, backlog reprocessado com as frases ligadas aos sentidos, previsão do dia seguinte conferida em 3 dias de uso, nota abaixo de 100 ms no servidor). Decisões no [ADR 0016](adr/0016-review-scheduling-and-session.md).

**Objetivo:** fechar o ciclo principal e criar o hábito diário de revisão.

**Escopo:**
- F-06: FSRS (lib oficial `fsrs` atrás do port `Scheduler`) com cartão de **significado**, criado ao concluir o enriquecimento. Sessão diária: vencidos primeiro, limites de novos e revisões, notas Again/Hard/Good/Easy.
- F-07: classificação `new` / `learning` / `review` / `mastered` / `leech`; filtro por estado na lista.
- F-08: exercício de **reconhecimento**.
- Modelo: `Card`, `ReviewLog` (com snapshots antes/depois).
- Configurações: retenção desejada, limites diários.
- Testes determinísticos com relógio injetável.

**Fora do escopo:** cloze, áudio, cartão de pronúncia, painel de estatísticas.

**Decisões necessárias:** q10 (limiares de `mastered`/`leech`). Padrão configurável: 60 dias e 5 lapsos.

**Pronto quando:** uma sessão de cerca de 10 minutos no celular roda sem esperas perceptíveis e no dia seguinte aparecem os cartões corretos.

---

## E4 — Áudio dos termos e das frases

**Status:** ✅ concluída em 2026-12-08 (PRs #24 e #25; validada em produção, blueprint T-018: backlog de 1.601 textos com áudio e custo zero dentro da franquia). [FRD](term-audio/frd-term-audio.md), [blueprint](term-audio/blueprint-term-audio.md).

**Objetivo:** ouvir como o termo e as frases soam, com voz natural, no detalhe do termo e na revisão.

**Escopo:**
- F-11: TTS do termo, das frases da IA, das frases de contexto e das frases próprias, gerado no worker depois do enriquecimento (que tem prioridade), guardado e reaproveitado; inclui o backlog.
- Botões de ouvir no detalhe e no cartão (frente e verso), ouvir frases a 0,75×, pré-carregamento do próximo cartão, reprodução automática opcional (desligada por padrão).
- Google Cloud TTS, voz Chirp 3 HD Achird ([ADR 0017](adr/0017-tts-google-cloud-chirp3.md)); arquivos no disco da VPS servidos pela API com a sessão ([ADR 0018](adr/0018-audio-storage-vps-volume.md)); ports `TTSProvider` e `AudioStorage`.
- Custo real (zero dentro da franquia mensal) no mesmo limite diário do enriquecimento, com trava mensal da franquia.
- Modelo: `AudioClip` (o áudio é também o item da fila, ADR 0014).

**Fora do escopo:** lacuna e progressão (em espera, abaixo), exportação (fim do MVP), gravação de voz (Fase 2), imagens.

**Decisões:** provedor de TTS (amostras ouvidas pelo usuário) e storage de arquivos, resolvidas no blueprint. q7 resolvida: sotaque americano, sem opção de troca.

**Pronto quando:** o termo e as frases tocam com voz natural e sem atraso no celular, inclusive os termos antigos.

> **Mudança de 2026-12-06:** a E4 original (áudio, lacuna e exportação) foi dividida para entregar o áudio antes. A lacuna e a progressão ficam em espera, para depois do áudio; a exportação vai para o fim do MVP.

---

## E5 — Frases com termos sorteados

**Status:** ✅ concluída em 2026-12-10 (PR #29; validada em produção, blueprint T-015: sorteio, avaliação, áudio da versão sugerida, gravação, histórico e exclusão conferidos na web e na PWA do Android). [FRD](sentence-production/frd-sentence-production.md), [blueprint](sentence-production/blueprint-sentence-production.md).

**Objetivo:** passar do vocabulário que o usuário reconhece para o que ele consegue usar, produzindo frases próprias com os termos que está estudando.

**Escopo:**
- F-20: o app sorteia N termos do usuário cujos cartões já começaram a ser revisados; o usuário escreve uma frase com eles; a IA avalia gramática e uso de cada termo no sentido certo, sugere melhorias e devolve uma versão mais natural, com feedback em pt-BR.
- Gravação da frase pelo usuário (além da escrita) e reprodução da própria voz, para ele ouvir e tentar melhorar a pronúncia; sem avaliação automática do áudio.
- Histórico das frases escritas, das gravações e das avaliações.

**Fora do escopo:** avaliação da gravação (transcrição e pronúncia) e frase só falada, sem escrita: segunda etapa da F-20, prevista na Fase 2 do roadmap, junto com F-09 e F-10 (depende de q15), influência no agendamento FSRS (prática separada, a reavaliar com o uso).

**Decisões necessárias (no brainstorming do FRD):** valor de N; critério do sorteio (estados de domínio que entram, peso para problemáticos); o que fazer com termos que não combinam (trocar um termo, aceitar duas frases curtas, a IA escolher o grupo); formato e limites do feedback; gravação: comparar com o áudio (TTS) da versão sugerida pela IA, guardar todas as tentativas ou só a última, e se entra no backup (o volume de áudio hoje fica fora, por guardar só arquivos regeráveis, [ADR 0018](adr/0018-audio-storage-vps-volume.md)); suporte a microfone na PWA do iOS.

**Pronto quando:** o usuário escreve frases com termos sorteados no celular e recebe, sem espera longa, uma avaliação que aponta se cada termo foi bem usado e como melhorar a frase.

> **Mudança de 2026-12-08:** entrega nova, inserida antes da descoberta de palavras (agora E6) e antes da repaginação de layout. Ordem combinada: E5 → lacuna, múltipla escolha e progressão (em espera) → repaginação → E6. Motivo: o usuário já usa o app todo dia e quer praticar o uso dos termos, não só o significado; isso entrega mais valor agora do que o layout novo. A tela será feita com os componentes atuais.

---

## F-21 — Vários idiomas de estudo (coreano primeiro)

**Status:** ✅ concluída em 2026-12-15 (PRs #32, #33 e #34; validada em produção, blueprint T-020: migração com o inglês intacto, termos coreanos com romanização, voz e prática, troca de idioma refletida entre aparelhos; o feedback da usuária do coreano, com traduções literais e pedido das formas por nível de fala, foi corrigido no PR #34 e os termos coreanos foram reprocessados com o prompt v4. O teclado coreano no Android (critério 7) não teve teste dedicado, mas nenhum problema apareceu no uso da usuária). [FRD](multi-language/frd-multi-language.md), [blueprint](multi-language/blueprint-multi-language.md), [ADR 0019](adr/0019-study-languages-as-courses.md).

**Objetivo:** permitir que uma segunda usuária, iniciante em coreano, use o app e dê feedback, e deixar o app pronto para outros idiomas sem mudar telas nem modelo a cada um.

**Escopo:**
- F-21: idiomas no perfil, idioma ativo num seletor com bandeira (no servidor, vale em todos os aparelhos), dados separados por idioma (termos, revisão, prática, contadores) e nível e limites diários por idioma.
- Enriquecimento com base comum e campos específicos (inglês: IPA e flexões; coreano: romanização, conjugações e nível de fala), definição em pt-BR para A1/A2, prompts e voz por idioma.
- Formulários compatíveis com o teclado coreano do celular (Android); suíte de isolamento entre usuários.
- Migração dos dados existentes para o inglês (não compatível com a versão anterior; rollback com `alembic downgrade 0006`, que apaga o coreano).

**Fora do escopo:** remover idioma do perfil, idioma nativo configurável, detecção automática do idioma (I-07), Hanja, TOPIK, romanização como resposta, idiomas além do inglês e do coreano.

**Pronto quando:** a usuária adiciona o coreano, captura, recebe romanização, conjugações e definição em pt-BR, ouve a voz coreana, revisa e pratica em Hangul no celular Android; o usuário existente vê tudo no inglês, sem perda; cada idioma só mostra os próprios dados.

> **Mudança de 2026-12-10:** entrega nova, inserida depois da E5 e antes do bloco em espera (lacuna, múltipla escolha e progressão), que passa a ser especificado já considerando vários idiomas.

---

## F-08 — Escada de exercícios na revisão (lacuna, múltipla escolha e progressão)

**Status:** ✅ concluída em 2026-12-21 (PRs #36 e #37; validada em produção, exceto a lacuna, que só aparece em cartões com 21 dias ou mais de estabilidade e é conferida no uso). [FRD](exercise-ladder/frd-exercise-ladder.md), [blueprint](exercise-ladder/blueprint-exercise-ladder.md).

Retirada da E4 original e especificada depois da F-21, já considerando o inglês e o coreano.

**Escopo:**
- F-08: escada **dentro da revisão diária**, no mesmo cartão e agendamento, com o degrau derivado da estabilidade (q9): **múltipla escolha** (abaixo de 7 dias), **escuta** alternando com **reconhecimento** (7 a 21 dias) e **lacuna** (21 dias ou mais), com limiares configuráveis.
- Distratores e frases de lacuna gerados pela IA **antes**, no worker, só para os cartões no degrau certo, com reconciliação, retentativa no dia seguinte e limite diário de custo; frase de lacuna com áudio.
- Lacuna com até 3 partes (termo separável), correção tolerante (outra forma do termo ou um erro de digitação → Hard), dica e tradução da frase; nota sugerida destacada e trocável; troca para reconhecimento sem penalidade; resposta só no servidor.

**Fora do escopo:** produção escrita de um termo (a F-20 cobre a escrita), treino livre fora da revisão (I-08), Easy automático por rapidez.

**Pronto quando:** os cartões aparecem no exercício do degrau certo no celular, com material pronto sem espera e custo dentro da estimativa, e a revisão segue funcionando quando falta material.

---

## Depois — Repaginação de layout e identidade visual

**Status:** ✅ concluída em 2026-12-22 (PRs #38, #39 e #40, em produção). O usuário conferiu no app os dias estudados e não viu problemas no Android; os testes continuam no uso diário. [FRD](redesign/frd-redesign.md), [blueprint](redesign/blueprint-redesign.md), [identidade](redesign/identity.md), [mockups](redesign/mockups.md), [ADR 0020](adr/0020-study-days-recorded.md).

Fora das entregas numeradas. Feita depois da E5 e da F-08 acima e antes da E6.

**Escopo:** marca Nexo (nome provisório) em todas as telas, navegação nova no celular e no desktop, estados vazios, de carregamento e de erro, e a parte inicial da F-12: ofensiva com recorde e calendário, meta do dia, contagens por estado e % de acertos.

**Dois PRs:**
1. **Base** (branch `feat/redesign`): dias estudados, meta e contagens no backend, compatível com a interface atual. Vai primeiro para começar logo a guardar os dias.
2. **Telas** (branch `feat/F-12-redesign`, criada da `main` depois do primeiro merge): toda a interface.

**Pronto quando:** os critérios de aceite do FRD valem em produção, no celular e no desktop, em inglês e coreano.

---

## Depois do MVP

Prioridades definidas pelo usuário em 2026-12-23. Têm precedência sobre as Fases 2 a 5 do overview. Cada item termina em deploy.

### Ciclo 1 — Beta fechado

**Objetivo:** deixar o app pronto para outras pessoas testarem, só por convite.

**Antes dos convites (decidido em 2026-12-26):** efeitos sonoros na revisão ([F-08](project-overview.md#f-08--tipos-de-exercício-progressão)), para melhorar a experiência. A F-22 fica para depois.

**A rever depois de alguns dias de uso: identidade sonora.** Ao testar do início ao fim (2026-12-26), os sons e a comemoração agradaram, mas o conjunto ainda não é reconhecível como "o som do Nexo". Pontos de partida: um motivo curto próprio que se repita nos sons principais e na abertura do app, e ouvir de novo as opções descartadas com o uso real em mente.

| Ordem | Item | Escopo |
|---|---|---|
| 1 | Correções de experiência | Tirar marcas como "(a)" que entregam a opção certa; tradução da frase junto da frase no verso do cartão; animação nos botões de áudio ao tocar; animações discretas na revisão (resposta, troca de cartão, verso e progresso) |
| 2 | Tradução das frases de contexto | ✅ Concluída em 2026-12-25 (PR #45). O worker traduz em segundo plano, em etapa própria, as frases de contexto novas, as existentes e as editadas; a tradução aparece no verso do cartão e na aba Origem ([FRD](context-translation/frd-context-translation.md), [blueprint](context-translation/blueprint-context-translation.md)). Conferida em produção na aba Origem com frases antigas em inglês; o verso do cartão, a edição da frase e o coreano são conferidos no uso |
| 3 | Ajustes de experiência | Bandeira no seletor de idioma e na tela Adicionar; sombra do botão Again sugerido; opção certa da múltipla escolha que se entregava pelo tamanho. ✅ Concluído em 2026-12-26; [colocações nas frases](#colocações-nas-frases-de-exemplo-descartado) testadas e descartadas |
| 4 | Domínio Nexo | ✅ Concluído em 2026-12-26. O app responde em `nexo.gbs-software.com.br`, e o `vocab.gbs-software.com.br` foi desativado, sem redirecionamento. Feito antes da F-22, porque o login com o Google e o e-mail dependem do domínio |
| 5 | F-25 | Lembretes por notificação no celular: primeira palavra, lembrete diário, ofensiva em perigo e volta após ausência, oferecidos pelo próprio app. Implementada; faltam as chaves na VPS, o deploy e a validação no celular ([FRD](reminders/frd-reminders.md), [blueprint](reminders/blueprint-reminders.md)) |
| 6 | F-26 | Horário local: dia, ofensiva, limites diários e lembretes no fuso de cada usuário, detectado pelo celular, no lugar do de Brasília. Implementada; faltam o deploy e a validação em Manaus ([FRD](local-time/frd-local-time.md), [blueprint](local-time/blueprint-local-time.md)) |
| 7 | F-27 | Estabilidade e monitoramento, antes do PR 2 da entrega A da F-22: limites de tempo e Sentry (PR 1) e telas de conexão (PR 2) ([blueprint](reliability/blueprint-reliability.md)). PR 1 implementado; faltam a configuração do Sentry, o deploy e a validação |
| 8 | F-22 | Três entregas, cada uma com deploy ([FRD](accounts/frd-accounts.md), [blueprint da A](accounts/blueprint-accounts.md)): (A) convite por link, cadastro com senha ou Google, interesses e limites de custo; (B) e-mail, "esqueci minha senha" e exclusão de conta; (C) textos legais e aceite, adiada para antes de abrir o cadastro a todos. O primeiro convite sai depois de A, B, F-23 e do convite a instalar o app ([I-20](ideas.md#i-20--convidar-a-instalar-o-app)). PR 1 de A (limites de custo, suspensão e interesses) em produção desde 2026-12-28 (PR #56); PR 2 (convite, cadastro e Google) em produção desde 2026-12-30 (PR #62), validado; conta nova pelo Google fica para o primeiro convite |
| 9 | F-23 | Reportar problema no conteúdo durante a revisão. Adiada em 2026-12-25 para depois da F-22, antes do primeiro convite: com dois usuários, o ganho agora é pequeno. Escopo já discutido no [overview](project-overview.md#f-23--reportar-problema-no-conteúdo) |
| 10 | F-24 | Captura escrevendo em português: a pessoa escreve o que quer dizer, vê como se diz no idioma ativo e salva com um toque ([FRD](portuguese-capture/frd-portuguese-capture.md), [blueprint](portuguese-capture/blueprint-portuguese-capture.md)). Implementada; faltam o deploy e a validação em produção. Antecipada em 2026-12-30 para antes da entrega B da F-22 e da F-23: o primeiro convite espera o app ter mais funcionalidades |

#### Colocações nas frases de exemplo (descartado)

Testado em 2026-12-26 e deixado de fora: o prompt atual (`enrich_term.v5`) foi mantido. A ideia era ligar as colocações do enriquecimento às frases de exemplo e exigir uma situação concreta em cada frase.

- **Teste:** 9 termos (5 em inglês, 4 em coreano), duas amostras por versão, com o Gemini no ambiente local.
- **Resultado:** ganho pequeno. O prompt atual já usa colocações nas frases com frequência; o novo deu um pouco mais de contexto em alguns termos, e "freaking out" continuou na lista de *freaking* apesar da regra contra isso.
- **Prompts em produção conferidos:** a tradução curta (`enrich_term.v5`) funciona, e os 18 conjuntos de distratores (`distractors.v2`) passaram na validação de primeira. Ressalvas: alguns distratores são fáceis de eliminar pelo sentido e 2 dos 54 saíram sem acento; rever só se incomodar no uso.

**Operação, em paralelo:**
- **Deploy:** a conexão SSH do GitHub Actions à VPS expira às vezes na porta 22, antes da autenticação (PRs #29, #39, #40 e #41); repetir o job resolve. Causa a confirmar na VPS (suspeita: bloqueio de IPs).
- **Lacuna (F-08):** não apareceu em produção porque exigia estabilidade de 21 dias **antes** da nota, e a revisão entrou no ar em 2026-12-06. O padrão de `EXERCISE_TIER3_DAYS` baixou para 14 em 2026-12-23, para os testadores a verem mais cedo; falta validá-la em produção.

**Pronto quando:** uma pessoa convidada cria a conta sozinha, recupera a senha, estuda e reporta um problema, sem ajuda do operador e com o custo limitado.

### Ciclo 2 — Prática com conteúdo e produção

**Objetivo:** reencontrar os termos em contexto e usá-los, por escrito e falando. Ordem **proposta**, a confirmar com o retorno do beta; um item por vez.

| Ordem | Item | Primeira versão |
|---|---|---|
| 1 | YouTube ([I-01](ideas.md#i-01--feed-dos-canais-de-inglês-do-youtube)) | Canais escolhidos, player oficial e captura com o minuto do vídeo; sem transcrição (q13) nem sugestão de canais |
| 2 | Minhas frases ([I-22](ideas.md#i-22--minhas-frases-do-dia-a-dia)) | Registrar frases do dia a dia em português ou no idioma estudado, com tradução, áudio, quando usar e categorias; sem repetição espaçada |
| 3 | Histórias (F-15) | Texto curto no nível do usuário com termos em estudo, áudio e transcrição que pode ser escondida |
| 4 | Diário (F-18) | Só texto, com poucas correções por entrada e os termos aprendidos que foram usados |
| 5 | Fala gravada ([I-10](ideas.md#i-10--fala-gravada-em-vídeo-com-feedback)) | Tema sugerido, só áudio; vídeo depende de haver ganho real |
| 6 | Conversação com IA ([I-15](ideas.md#i-15--conversação-com-a-ia)) | A definir; a mais cara e complexa |

## Fluxo de trabalho por entrega

- **E0:** `scaffolding-brainstorm` → `scaffolding-blueprint` → `scaffolding-development` → `scaffolding-review`.
- **Entregas com regra de negócio relevante** (E2, E3, E5 e os ciclos seguintes): fluxo completo `feature-spec-brainstorm` → `feature-blueprint` → `feature-development` → `feature-review`.
- **Entregas simples, de CRUD** (ex.: E1): **trilha leve**, com um FRD curto (escopo, regras, critérios de aceite) e implementação direta, sem blueprint nem relatórios intermediários. O `feature-review` é opcional. Em caso de dúvida sobre qual trilha usar, perguntar ao usuário.
