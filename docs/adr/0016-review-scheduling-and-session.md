# 0016 — Agendamento FSRS e sessão de revisão sem estado

- **Status:** Aceita
- **Data:** 2026-12-06

## Contexto

A E3 ([FRD](../spaced-repetition/frd-spaced-repetition.md), [blueprint](../spaced-repetition/blueprint-spaced-repetition.md)) introduz a revisão diária com FSRS (F-06), o estado de domínio (F-07) e o exercício de reconhecimento (F-08). Três pontos pediam decisão:

- **A lib `fsrs` 6.3.4** (implementação oficial em Python) não tem estado "novo": o cartão nasce em `Learning`, passo 0. O fuzz (variação aleatória do intervalo) usa o `random()` global. Calcular a prévia de cada botão ("Good · 4 d") e depois gravar a nota daria dois sorteios, e o intervalo gravado poderia diferir do que o usuário viu.
- **A sessão** precisa lidar com passos de 1 e 10 minutos que vencem no meio dela, com a virada do dia (meia-noite de Brasília), com mudanças de limites e com "fechar o app e continuar depois", sem tela de carregamento entre cartões.
- **O domínio** (novo, aprendendo, em revisão, dominado, problemático) depende de limiares configuráveis, e mudar um limiar deve reclassificar todos os termos na hora (RN-013).

## Decisão

- **FSRS atrás do port `Scheduler`** (`ports/scheduler.py`), implementado por `FsrsScheduler` (`adapters/scheduling/`), com `fsrs>=6.3.4,<7`. Parâmetros padrão, retenção das configurações, passos de 1 e 10 min e reaprendizado de 10 min.
- **"Novo" é controlado pelo app:** `cards.reps = 0`.
- **Fuzz determinístico:** o fuzz da lib fica desligado. O adapter aplica um fuzz próprio, com as faixas de `fsrs.scheduler.FUZZ_RANGES` e a mesma fórmula da lib, sorteado com `random.Random(seed)` e semente `"{card_id}:{reps}"`. A prévia dos botões e a gravação da nota usam a mesma semente, então o intervalo gravado é o que o usuário viu (como no Anki).
- **Sessão sem estado no servidor:** `GET /review/session`, a nota (`POST /cards/{id}/reviews`) e o desfazer (`POST /reviews/{id}/undo`) recalculam a sessão a partir do banco e devolvem o resumo e o próximo cartão completo (frente, verso, prévia dos intervalos). O cliente guarda só o cartão atual, a fase da tela, o instante em que a frente apareceu e o id da última nota. A montagem (`domain/review.py: plan_session`) é pura e recebe todos os candidatos do usuário.
- **Domínio derivado na leitura, nunca gravado:** `mastery()` em Python para exibir e `mastery_sql()` (`CASE` equivalente) para o filtro da lista; um teste compara as duas.
- **Concorrência por versão:** `cards.version` com `SELECT … FOR UPDATE`. A nota é recusada (`409 card_stale`) se a versão mudou desde a apresentação. Nota, desfazer e suspender/reativar incrementam a versão; o `PATCH /cards/{id}` só incrementa quando o valor de `suspended` muda.
- **Desfazer pelo snapshot:** cada `review_logs` guarda `state_before` e `state_after`. Desfazer restaura `state_before` e apaga o log, e só vale para o último log do cartão com `cards.version = card_version_after`.

### Alternativas descartadas

- **Sessão pré-montada no cliente** (lista de cartões baixada no início): exigiria replicar no cliente os passos de minutos, a virada do dia e os limites, e a sessão ficaria desatualizada ao trocar de aparelho ou de aba.
- **Fuzz da lib:** a prévia e a gravação divergiriam, e os testes não seriam determinísticos.
- **Domínio gravado em coluna:** mudar um limiar exigiria recalcular todos os cartões, e o valor gravado poderia ficar desatualizado em relação ao estado do FSRS.

## Consequências

- O fuzz próprio replica um detalhe interno da lib (`_get_fuzzed_interval`) e importa `FUZZ_RANGES`. A versão fica fixada em `<7`, e os testes do adapter comparam as faixas com valores calculados à mão, então quebram se a lib mudar.
- A prévia e o resultado só divergem se a nota cruzar um limite de 24 h desde a última revisão entre a exibição e o toque (raro, ±1 dia).
- Há uma ida ao servidor por cartão, e cada resposta recalcula a sessão inteira. Com centenas a poucos milhares de cartões, a meta é menos de 300 ms no servidor, medida pelo log `review_graded`. Se não bastar, a consulta de candidatos pode se limitar aos vencidos até amanhã e aos novos.
- Os testes usam o `FsrsScheduler` real (lib pura e determinística com a semente), sem fake; o `FakeClock` controla o tempo.
- O histórico (`review_logs`) permite otimizar os parâmetros do FSRS no futuro.
- O mesmo cartão (`skill = meaning`) e o mesmo port servirão aos próximos tipos de exercício e à habilidade de pronúncia; os enums de `skill`, `exercise_type` e `rating_source` já preveem a ampliação.

## Atualização (F-08, 2026-12-16)

A escada de exercícios ([FRD](../exercise-ladder/frd-exercise-ladder.md)) põe outros exercícios no mesmo cartão (`skill = meaning`) e no mesmo agendamento, sem estado novo de sessão:

- **Exercício recalculado na leitura, nunca gravado:** o degrau vem da estabilidade atual (abaixo de `EXERCISE_TIER2_DAYS` = 7 d, múltipla escolha; até `EXERCISE_TIER3_DAYS` = 14 d (21 até 2026-12-23), escuta alternando com reconhecimento; acima, lacuna), do material pronto e do último log do cartão. Sem material, o cartão cai no reconhecimento. Mudar os limiares reclassifica na hora, como o domínio.
- **Resposta só no servidor:** a sessão entrega só a frente do exercício. A resposta, o verso, o resultado e a nota sugerida vêm de `POST /cards/{id}/exercise/reveal`; a dica da lacuna, de `POST /cards/{id}/exercise/hint`. Nenhum dos dois grava nada. Se o exercício recalculado não for o que o cliente respondeu (enriquecimento editado, material trocado), a resposta é `409 exercise_stale`.
- **A nota sugerida é recalculada ao gravar** (a mesma correção do `reveal`), e a nota do usuário prevalece. A nota **nunca é recusada por causa do material**: se ele sumiu entre a resposta e a nota, ela é gravada sem sugestão. `review_logs` passa a guardar o exercício apresentado, a troca para reconhecimento, a resposta, a sugestão, a dica e a frase de lacuna.
- **Desfazer reapresenta o mesmo exercício:** as opções da múltipla escolha são embaralhadas com a semente do fuzz, e a frase de lacuna usada volta a ser não usada (a lacuna usa sempre a mais antiga pronta).

## Atualização (repaginação, 2026-12-22)

A meta do dia ([FRD da repaginação](../redesign/frd-redesign.md), RN-005) usa a mesma sessão recalculada, sem estado novo no servidor:

- **Meta derivada na leitura** (`day_goal`): cartões distintos da fila do modo normal, já feitos e restantes, por idioma. Vem em `summary.goal` e não depende de `extend`. Um cartão que ainda volta em minutos conta como restante. `summary.total` não deve ser somado aos `done_*`, porque inclui cartões que já receberam nota e ainda voltam.
- **`review_logs.beyond_goal`** marca, ao gravar, a nota de um cartão que só apareceu por causa de "Continuar revisando"; depois da nota não há como distingui-lo de um cartão da meta. O cartão com alguma nota assim no dia fica fora da meta, inclusive quando volta em minutos. A verificação só roda com `extend`, sem custo na sessão normal.
- **Novos depois dos extras:** se houve extra hoje, a sessão normal não oferece mais cartões novos até o dia seguinte; eles seguem em "Continuar revisando", como extras. Sem isso, zerar as vencidas liberaria os novos e reabriria uma meta já cumprida. Ajusta a RN-009 da E3. Desfazer o único extra do dia libera os novos de novo.
- **Dias estudados** são a exceção ao "derivar na leitura": ficam gravados em `study_days` ([ADR 0020](0020-study-days-recorded.md)).

## Atualização (F-26, 2026-12-27)

O dia dos limites, dos contadores e dos vencimentos deixa de ser o de Brasília e passa a ser o do fuso da conta ([ADR 0022](0022-account-time-zone.md)). Os contadores do dia e o desfazer usam `review_logs.study_day`, gravado em cada nota.

## Atualização (F-24, captura em português, 2026-12-30)

Um termo capturado em português guarda o sentido que a pessoa queria dizer ([blueprint](../portuguese-capture/blueprint-portuguese-capture.md)). Na escolha da frente (`select_front`), quando o rodízio cai nas frases da IA, entram só as dos sentidos pretendidos; sem nenhuma, todas. As frases de contexto da pessoa continuam com prioridade. Nada muda no agendamento nem no estado guardado.
