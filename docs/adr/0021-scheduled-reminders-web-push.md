# 0021 — Lembretes agendados no worker e Web Push com VAPID

- **Status:** Aceita
- **Data:** 2026-12-26

## Contexto

A F-25 ([FRD](../reminders/frd-reminders.md), [blueprint](../reminders/blueprint-reminders.md)) envia notificações ao celular em horários definidos: o do lembrete, escolhido pelo usuário, e 21h30, para a ofensiva em perigo. É a primeira tarefa do app que depende de hora marcada, e a primeira que fala com um serviço de push.

As forças em jogo:

- O worker ([ADR 0014](0014-postgres-queue-and-worker-service.md)) é um laço sequencial. Um item pode levar minutos, entre tentativas e tempo limite, e o aviso tem no máximo 1 hora de tolerância (RN-014, RN-016).
- Reiniciar o worker no horário do envio não pode duplicar avisos (RN-015).
- O Web Push não tem como confirmar que um envio de resultado incerto saiu, nem oferece chave de idempotência.
- O service worker era gerado inteiro pelo `vite-plugin-pwa` e não tratava `push` nem `notificationclick`.

## Decisão

- **Envio numa tarefa assíncrona própria, dentro do processo `worker`**, ao lado do heartbeat. Ela acorda a cada 30 segundos, com sessões de banco próprias, e não passa pelas filas de IA. Um erro numa volta é registrado e não derruba a tarefa nem o laço das filas.
- **Uma linha por conta, dia e horário em `reminder_slots`, gravada e confirmada antes do envio.** A linha registra também a decisão de não avisar. Chaves únicas (`user_id, day, slot`) e (`user_id, day, kind`) impedem a repetição, mesmo com dois processos.
- **Nova tentativa só depois de recusa certa** (429, 503 ou falha ao conectar), guardada em memória, até o fim da tolerância. Resultado incerto (tempo esgotado depois de conectar, outros 5xx) e reinício do worker não geram nova tentativa.
- **Web Push com VAPID, atrás do port `PushSender`.** `pywebpush` cifra a mensagem, `py-vapid` assina, e o envio é pelo `httpx`, que o projeto já usa. Assim, o endereço do aparelho não aparece em mensagens de exceção da biblioteca. `Topic` e `tag` iguais fazem o segundo aviso substituir o primeiro; o `TTL` é a validade do aviso.
- **Chave privada em `/run/secrets/vapid_private_key`, só no `worker`.** A pública não é segredo: fica em `VAPID_PUBLIC_KEY` e a API a entrega ao app. O worker confere no início se as duas formam par.
- **O aparelho registrado pertence à sessão de login** (`push_devices`, chave `session_id`, apagado em cascata). Sair da conta retira o registro sem código próprio.
- **Service worker próprio, com `injectManifest`** (`frontend/src/sw/`), que repete o comportamento anterior (precache, navegação, atualização pelo aviso "Nova versão disponível", nada de `/api`) e acrescenta push e clique.

### Alternativas descartadas

Agendamento:

- **Conferir o horário no começo do laço das filas:** menos código, mas o aviso esperaria o item em curso, e qualquer etapa lenta nova passaria a atrasar os avisos.
- **Contêiner próprio:** isolaria mais, ao custo de outro processo Python com memória, healthcheck e passo no deploy, para poucos envios por dia.
- **Cron ou timer do systemd na VPS:** levaria regra de negócio para fora do repositório e do deploy automático.
- **Tarefa na API:** a API pode ganhar mais processos, e cada um tentaria enviar. Ela também passaria a ter a chave privada.

Push:

- **Firebase Cloud Messaging:** exige projeto e SDK no frontend e deixa os aparelhos presos ao provedor. O Web Push entrega no Chrome do Android pelo mesmo caminho, sem conta nem custo.
- **Biblioteca `webpush`:** também só cifra e assina, mas exige um e-mail de contato, que iria a terceiros. O VAPID aceita a URL do app no lugar.
- **`webpush()` do `pywebpush`, com envio:** as exceções incluem a resposta do serviço, e o cliente HTTP seria outro.

Service worker:

- **`generateSW` com `importScripts` de um arquivo público:** mudaria menos a configuração, mas o código ficaria em JavaScript sem tipos, fora do lint e do build.

## Consequências

- O secret precisa existir na VPS **antes** do merge: o `docker compose up` falha se faltar o arquivo.
- Trocar o par de chaves invalida todos os registros. O app se registra de novo ao ser aberto; até lá, aquele aparelho não recebe.
- Um aviso pode se perder se o worker cair entre gravar a linha e enviar. É a escolha da RN-015.
- O service worker passa a ser código do projeto: mudanças nele precisam preservar a atualização pelo aviso e a exclusão de `/api`.
- O registro só aceita endereços dos serviços de push conhecidos (Google, Mozilla, Apple e Microsoft), porque o servidor faz requisições a esse endereço. Um navegador com outro serviço exige incluir o domínio na lista.
- O dado do aparelho nunca vai para o log; só o domínio do serviço e o código da resposta.
- A migração `0014` só cria tabelas: a imagem anterior roda no schema novo.

## Atualização (F-26, 2026-12-27)

Os horários dos lembretes, inclusive o das 21h30, valem no fuso da conta ([ADR 0022](0022-account-time-zone.md)). Um horário que já tinha passado quando o fuso mudou não dispara.
