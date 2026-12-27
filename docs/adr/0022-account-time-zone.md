# 0022 — Dia no fuso da conta

- **Status:** Aceita
- **Data:** 2026-12-27

## Contexto

O app calculava o "dia" em Brasília para todas as contas: limites e contadores da revisão ([ADR 0016](0016-review-scheduling-and-session.md)), dias estudados ([ADR 0020](0020-study-days-recorded.md)) e lembretes ([ADR 0021](0021-scheduled-reminders-web-push.md)). Os usuários atuais moram em Manaus: para eles, o dia vira às 23h e o lembrete chega uma hora antes. A F-26 ([FRD](../local-time/frd-local-time.md), [blueprint](../local-time/blueprint-local-time.md)) passa o dia para o fuso de cada conta.

As forças em jogo:

- O fuso pode mudar entre dar uma nota e desfazê-la, e o desconto precisa sair do dia em que a nota foi contada.
- O dia do calendário pode se repetir ou ser pulado numa viagem, sem repetir avisos nem perder o que já foi estudado.
- O limite de gasto com IA, a franquia de áudio e as novas tentativas automáticas são controles da operação, iguais para todas as contas.

## Decisão

- **O fuso fica em `users.time_zone`**, como região IANA (`America/Manaus`), nulo enquanto nenhum aparelho o informar. Nulo ou desconhecido equivale a Brasília. `users.time_zone_changed_at` guarda a última troca.
- **O aparelho informa e o servidor decide.** Ao abrir o app ou voltar a ele, o app envia a região e o tipo de aparelho (`PUT /time-zone`). O celular define e substitui; o computador só define se a conta não tem fuso.
- **O fuso é parâmetro obrigatório** nas funções que dependem do dia do usuário (`local_date`, `local_day_start`). Não há valor padrão: esquecer o fuso é erro de tipo, não um cálculo silencioso em Brasília.
- **Os controles da operação continuam em `day_start_utc`**, sempre em Brasília, sem mudança.
- **O dia de cada nota é gravado** em `review_logs.study_day`. Os contadores do dia e o desfazer usam esse valor, em vez de recalcular o dia pelo instante da nota.
- **Trocar o fuso não dispara aviso atrasado:** o horário só vale se for posterior a `time_zone_changed_at`, para o lembrete e para a ofensiva. A chave única por dia e horário de `reminder_slots` impede a repetição quando o dia do calendário se repete.

### Alternativas descartadas

- **Guardar a diferença em horas:** não acompanha o horário de verão.
- **Fuso enviado em cada requisição, sem guardar:** o worker precisa dele para os lembretes, sem o app aberto, e dois aparelhos dariam dias diferentes para a mesma conta.
- **Fuso em `user_settings`:** a linha só existe depois de salvar as configurações. A conta sempre tem a linha em `users`, que cada requisição já lê ao validar a sessão.
- **Recalcular o dia da nota pelo instante:** depois de uma troca de fuso, o desfazer descontaria de outro dia, e notas do começo ou do fim do dia sumiriam dos contadores.
- **Atualizar `schedule_updated_at` na troca:** protege só o lembrete. O aviso da ofensiva usa a data de ativação, que também reinicia a contagem da volta após ausência.

## Consequências

- Substitui o "dia de Brasília" dos ADRs 0016, 0020 e 0021; o resto deles continua valendo.
- Código novo que dependa do dia do usuário recebe o fuso da conta; controle de operação usa `day_start_utc`.
- Todo lugar que grava uma nota precisa gravar `study_day` com o mesmo dia passado a `record_activity`.
- Dias já gravados não são recalculados, nem na primeira detecção.
- A migração `0016` é compatível com a imagem anterior: `study_day` tem como padrão no banco o dia de Brasília, que é como ela conta.
- Datas e horas exibidas de registros (rodadas, capturas) continuam formatadas pelo navegador, no fuso do aparelho.
