# 0025 — Monitoramento com Sentry

- **Status:** Aceita
- **Data:** 2026-12-28

## Contexto

Os usuários encontraram telas travadas e em branco, e só soubemos porque avisaram. O servidor não registra uma requisição que nunca chegou, e o app não registra nada. Os logs da API ficam no container, que cada deploy recria, então o histórico some. Com convidados (F-22), depender de relatos deixa de funcionar.

É preciso ver o caminho inteiro, do toque no celular à consulta no banco, sem expor o que as pessoas estudam.

## Decisão

- **Sentry (SaaS), plano gratuito, dados na União Europeia**, no app, na `api` e no `worker`: erros, tempo das requisições, logs e um monitor externo de disponibilidade.
- **O app envia direto ao Sentry**, sem passar pela VPS: uma queda da VPS precisa aparecer. Sem rede, os eventos ficam guardados no aparelho e saem depois.
- **Coleta mínima, por lista do que é permitido.** O padrão do SDK inclui IP, corpos de requisição e prompts de IA; tudo isso fica desligado. A conta é identificada só pelo id interno. Nunca saem e-mail, termos, frases, buscas, gravações, prompts nem respostas da IA. Sem gravação de tela.
- **É opcional:** sem DSN, nada é enviado (desenvolvimento, testes e CI).
- **Não é um port.** Monitoramento é transversal, como o logging: fica em `core/` no backend e num módulo só no frontend. `domain/` e `application/` não o conhecem.

## Alternativas consideradas

- **New Relic:** plano gratuito amplo (100 GB por mês), mas voltado a infraestrutura maior e mais complexo de operar.
- **Datadog:** cerca de US$ 46 por mês por servidor com APM.
- **Grafana Cloud:** bom plano gratuito, mas a ligação entre app e API e o agrupamento de erros exigem mais montagem.
- **Ferramenta própria na VPS** (GlitchTip, Sentry self-hosted): cai junto com o que deveria vigiar e consome memória da máquina compartilhada.
- **Endpoint próprio que repassa ao Sentry (túnel):** escapa de bloqueadores de anúncio, mas perde os eventos justamente quando a VPS não responde.

## Consequências

- Mais um serviço recebe dados: a política de privacidade da F-22 precisa citá-lo antes do primeiro convite.
- A região não pode ser trocada depois. Dados da conta do operador e configurações do Sentry ficam nos EUA mesmo assim.
- O plano gratuito tem um usuário no painel, 5 mil erros, 5 milhões de spans e 5 GB de logs por mês, com 30 dias de histórico. Limites de envio no app evitam que uma falha repetida gaste a cota.
- Bloqueadores de anúncio podem impedir o envio em alguns navegadores.
- Campo novo de log só chega ao Sentry se entrar na lista permitida.
- O app fica maior; o aumento é medido na implementação.
