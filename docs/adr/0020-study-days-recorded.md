# 0020 — Dias estudados gravados com contador

- **Status:** Aceita
- **Data:** 2026-12-22

## Contexto

A repaginação ([FRD](../redesign/frd-redesign.md), [blueprint](../redesign/blueprint-redesign.md)) traz a parte inicial da F-12: ofensiva (dias seguidos de estudo), recorde e calendário. Um dia é estudado quando o usuário dá ao menos uma nota numa revisão ou tem ao menos uma frase avaliada na prática, em qualquer idioma (RN-001).

Os registros que provam o estudo não são permanentes: `review_logs` é apagado em cascata com o cartão (exclusão ou fusão do termo), e `practice_attempts`, com a rodada. A RN-004 exige que o dia continue estudado depois dessas exclusões e só deixe de ser quando a única atividade dele for desfeita.

## Decisão

- **Tabela própria `study_days`** (PK `user_id, day`; `activity_count >= 1`), sem ligação com cartões, termos nem rodadas. `day` é o dia de Brasília do instante da atividade. Não tem idioma: a ofensiva é da conta.
- **Contador de atividades.** Cada nota e cada frase avaliada somam 1, com upsert na mesma transação que grava a atividade, para que duas notas simultâneas somem 2. Desfazer uma nota subtrai 1 do dia **em que ela foi dada**; ao chegar a zero, a linha é apagada. Excluir termo ou rodada não mexe no contador.
- **Ofensiva, recorde e situação derivados na leitura** (`domain/progress.py`, puro), como o domínio no [ADR 0016](0016-review-scheduling-and-session.md). Desfazer a nota que criou um recorde o devolve ao valor anterior sem código próprio.
- **Histórico recuperado na migração `0011`**, a partir das revisões e tentativas que ainda existem.

### Alternativas descartadas

- **Derivar os dias dos registros:** sem tabela nova, mas excluir um termo ou uma rodada apagaria dias já estudados e quebraria a ofensiva.
- **`ON DELETE SET NULL` em `review_logs`:** preservaria os registros, mas deixaria linhas sem cartão, e portanto sem idioma, em toda consulta do histórico, e ainda exigiria o mesmo nas tentativas de prática.
- **Só marcar o dia (booleano):** ao desfazer uma nota, não haveria como saber se ela era a única atividade, porque as outras do mesmo dia podem já ter sido apagadas.
- **Gravar ofensiva e recorde:** seria mais um estado para manter correto ao desfazer e na virada do dia, para economizar a leitura de poucas centenas de linhas por ano.

## Consequências

- Toda atividade nova que deva contar como estudo precisa chamar `record_activity` antes do `commit`; se puder ser desfeita, `release_activity`.
- `activity_count` não é a quantidade de registros existentes: depois de exclusões, ele é maior. Não serve como estatística de revisões.
- Dias cujos registros já tinham sido excluídos antes da migração não voltam.
- A migração só acrescenta (tabela e coluna com valor padrão), então a imagem anterior roda no schema novo. Durante um rollback, porém, ela não grava os dias: ao voltar para a versão nova, é preciso recuperá-los pelos registros. O `downgrade` apaga a tabela e perde os dias que só existiam nela.

## Atualização (F-26, 2026-12-27)

`study_days.day` é o dia no fuso da conta, e não mais o de Brasília ([ADR 0022](0022-account-time-zone.md)). Os dias já gravados não são recalculados. No desfazer, o dia a descontar vem de `review_logs.study_day`, mesmo que o fuso tenha mudado depois da nota.
