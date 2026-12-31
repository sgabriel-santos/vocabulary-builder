# 0014 — Fila no Postgres e serviço `worker`

- **Status:** Aceita
- **Data:** 2026-12-04

## Contexto

A E2 enriquece cada termo capturado com uma chamada a um LLM, que leva segundos e pode falhar, esgotar o limite de taxa ou esbarrar no limite diário de custo. A captura e a importação em lote precisam responder em menos de 300 ms sem esperar a IA. Também há um backlog da E1 (termos `pending`) para processar na ordem de captura.

O overview deixava em aberto (§15, q4) se a fila seria `arq` + Redis ou uma tabela no Postgres. O ADR 0010 já previa uma única imagem para API, migração, CLI e worker.

## Decisão

- **O próprio termo é o item da fila.** Colunas em `terms` (`queued_at`, `processing_id`, `reprocess_requested`, `new_context_pending`, entre outras). A fila é `status = 'pending' ORDER BY queued_at, id`, com índice parcial `ix_terms_queue`.
- **Reserva com `FOR UPDATE SKIP LOCKED`** numa transação curta, que passa o termo para `enriching` e grava um `processing_id`. A chamada ao LLM roda **fora de transação**: captura e edição nunca esperam a IA. Um resultado só é gravado se o `processing_id` ainda for o mesmo (o termo pode ter sido editado ou excluído no meio).
- **Worker sequencial:** um termo por vez, sem concorrência interna. Quando a fila está vazia, consulta de novo a cada `WORKER_POLL_SECONDS` (5 s).
- **Serviço `worker` próprio** no compose de produção, com a imagem `api` (`python -m app.workers`). Só ele recebe o segredo do provedor. Na partida, devolve termos `enriching` órfãos para `pending`; no SIGTERM, termina o termo em curso (`stop_grace_period: 90s`).
- **Healthcheck por heartbeat:** uma tarefa paralela toca um arquivo a cada 10 s, inclusive durante uma chamada longa ao LLM; o container fica `unhealthy` se o arquivo tiver mais de 60 s. O `deploy.sh` espera o worker `healthy` antes de dar o deploy por concluído.

## Alternativas consideradas

- **Tabela genérica de jobs:** um item por tarefa, com payload. Duplicaria o estado que já existe em `terms` (status, posição, reprocessamento) e exigiria manter os dois em sincronia. Fica para quando houver jobs que não são termos (E3+), se o padrão do termo como item não servir.
- **`arq` + Redis:** mais um serviço para operar, monitorar e incluir no backup, sem ganho para um único usuário com dezenas de termos por dia.
- **Processamento na própria API** (`BackgroundTasks` ou tarefa em segundo plano): perde trabalho a cada deploy, disputa CPU e memória com as requisições e complica o encerramento seguro.

## Consequências

- Nenhuma infraestrutura nova: o backup do Postgres cobre a fila.
- Captura e importação seguem rápidas; o enriquecimento é assíncrono e o frontend consulta o status (polling). Trocar o polling por WebSocket fica como evolução futura.
- Throughput limitado a um termo por vez (cerca de 2 a 3 s cada). Basta para o uso pessoal; paralelizar exigiria rever o limite diário de custo, que hoje é checado a cada reserva.
- Novos jobs de outras entregas devem avaliar primeiro se cabem no mesmo padrão (a entidade como item da fila) antes de introduzir uma tabela de jobs.

## Atualização (E4, 2026-12-07)

O áudio (F-11, ADR 0017) seguiu o mesmo padrão, com uma diferença: o item da fila é o próprio áudio, não o termo.

- **`audio_clips` é o áudio e o item da fila** (`status = 'pending' ORDER BY queued_at, id`, índice parcial `ix_audio_clips_queue`, reserva com `SKIP LOCKED` e `processing_id`, como em `terms`). Um áudio pode servir a vários termos (mesmo texto), então não cabe em colunas de `terms`.
- **Reconciliação em vez de gatilhos:** com a fila de enriquecimento vazia, no máximo a cada `WORKER_POLL_SECONDS`, o worker compara o conjunto desejado (textos com áudio dos termos com enriquecimento vigente) com os clips existentes, numa transação: insere os que faltam e apaga os sem uso (e depois os arquivos). Isso cobre geração inicial, texto novo ou alterado, backlog, limpeza, fusão, reprocessamento e troca de voz, sem tocar nos casos de uso das E1 a E3. É idempotente.
- **Laço único no worker** (`workers/loop.py`): enriquecimento → reconciliação → um áudio. O enriquecimento é tentado antes de cada áudio, então uma captura espera no máximo uma síntese (~1 s). Erros de configuração do TTS pausam só a fila de áudio.
- Continua sem tabela genérica de jobs: o critério do último item das Consequências se manteve.

## Atualização (E5, 2026-12-09)

A prática de frases (F-20) tem o usuário esperando na tela pela avaliação ("poucos segundos"), e o worker é sequencial e fica atrás do backlog. Por isso, parte do trabalho com provedores passou para a `api`, sem mudar o padrão da fila:

- **A avaliação da frase é síncrona na API**, não é item de fila. Roda numa tarefa com sessão própria, aguardada com `asyncio.shield`: se o cliente sair da tela, a avaliação termina e é gravada. A `api` passa a receber o segredo do Gemini (ADR 0015). Nada é gravado antes da avaliação, então uma falha não deixa rastro além do registro das chamadas.
- **O áudio da versão sugerida é sintetizado na mesma requisição**, depois de gravar a tentativa, com a mesma guarda da fila de áudio: o clip é inserido em `audio_clips` e reservado com `FOR UPDATE SKIP LOCKED` e `processing_id`; o resultado só é gravado se o `processing_id` bater. Se a síntese falhar, ou se a trava mensal ou o limite diário impedirem, o clip fica `pending` e o **worker o gera na vez dele** (fallback). A `api` passa a receber a credencial do TTS (ADR 0017).
- **A reconciliação inclui as versões sugeridas** (`practice_attempts.suggested_text`) no conjunto desejado: o clip criado pela `api` não é apagado, e a exclusão da rodada leva à limpeza do áudio sem código novo.

Limitações aceitas:

- **Deploy durante uma avaliação** a perde: nada é salvo, como numa falha; o usuário envia de novo.
- **Reinício do worker durante uma síntese da `api`:** o `reset_interrupted_audio` da partida devolve para `pending` também o clip que a `api` está sintetizando, e o worker pode sintetizá-lo de novo (custo de um áudio a mais, zero dentro da franquia). É raro. Para não perder o arquivo, o descarte do resultado só apaga o arquivo quando o clip não existe mais; se ele existe com outro `processing_id`, a outra reserva grava a mesma chave.
- **Queda só da `api` durante uma síntese:** o clip fica `generating` até a próxima partida do worker, que é quem devolve clips interrompidos para a fila. Num deploy os dois reiniciam; numa queda isolada da `api`, `dc restart worker` resolve (runbook, seção 10.4).

## Atualização (F-08, 2026-12-16)

A escada de exercícios ([FRD](../exercise-ladder/frd-exercise-ladder.md), [blueprint](../exercise-ladder/blueprint-exercise-ladder.md)) gera material com a IA antes da revisão: distratores da múltipla escolha e frases da lacuna. Seguiu o padrão do áudio:

- **O material é o item da fila.** `term_distractors` (um por termo) e `gap_sentences` (várias por cartão) têm `pending → generating → ready | failed`, `queued_at` e `processing_id`, com reserva por `FOR UPDATE SKIP LOCKED` e gravação só se o `processing_id` bater. Cada linha guarda a `terms.enrichment_revision` de origem, que sobe a cada mudança do enriquecimento, e só vale se for igual à atual.
- **Reconciliação, sem gatilhos nos casos de uso:** a cada `WORKER_POLL_SECONDS`, junto com a do áudio, o worker cria os itens pendentes dos cartões no degrau certo (distratores no degrau 1, frase de lacuna no 3) e apaga os que não servem mais (degrau mudou, enriquecimento novo). Material `failed` volta à fila no dia seguinte (horário de Brasília), sem retentativa em laço; até lá o cartão cai no reconhecimento.
- **Ordem do laço:** enriquecimento → reconciliação → um item de material → um áudio. O enriquecimento continua com prioridade; o material vem antes do áudio porque o áudio da frase de lacuna depende dela. O limite diário de custo vale para o material como para o enriquecimento.
- **Frases usadas ficam guardadas** (o histórico as referencia e o prompt recebe as últimas 5 do cartão para variar); o áudio só é mantido para as não usadas e a última usada de cada cartão.
- Continua sem tabela genérica de jobs.

## Atualização (F-02, tradução das frases de contexto, 2026-12-25)

As frases de contexto passaram a ser traduzidas pelo worker ([FRD](../context-translation/frd-context-translation.md), [blueprint](../context-translation/blueprint-context-translation.md)), numa fila própria, separada do enriquecimento:

- **A tradução é o item da fila.** `occurrence_translations` (no máximo uma linha por ocorrência) tem `pending → generating → ready | failed` e `processing_id`, com reserva por `FOR UPDATE SKIP LOCKED` e gravação só se o `processing_id` bater. Editar a frase apaga a linha, e um resultado atrasado não acha onde gravar.
- **Reconciliação, sem gatilhos na captura, na importação ou na fusão:** o worker cria as linhas pendentes das frases de termos já enriquecidos (o que também traduz o acervo antigo) e reabre as `failed` no dia seguinte, por até 3 dias.
- **Prioridade:** enriquecimento → reconciliação → uma tradução → um item de material → um áudio. Dentro da fila, a frase capturada mais recentemente sai primeiro. O limite diário de custo vale como para o enriquecimento.
- **Pausa:** erro de configuração do LLM pausa só a fila de tradução por 10 minutos e não conta como falha, para uma chave inválida não fazer o app desistir das frases.
- Continua sem tabela genérica de jobs.

## Atualização (F-24, captura em português, 2026-12-30)

A busca de um termo a partir de um texto em português ([FRD](../portuguese-capture/frd-portuguese-capture.md), [blueprint](../portuguese-capture/blueprint-portuguese-capture.md)) é o segundo uso síncrono da IA na `api`, pelo mesmo motivo da avaliação da prática: a pessoa espera o resultado na tela.

- **Não é item de fila.** `POST /terms/suggestions` chama a IA numa tarefa com sessão própria, aguardada com `asyncio.shield`: se a pessoa sair, o custo ainda é registrado. A busca não grava termo nem ocorrência.
- **Salvar continua na fila:** `POST /terms/from-portuguese` cria o termo pendente e a ocorrência, e o worker o enriquece como qualquer outro.
- **Limitação aceita:** um deploy durante a busca a perde; a pessoa busca de novo.
