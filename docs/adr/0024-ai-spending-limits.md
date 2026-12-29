# 0024 — Limites de gasto com IA por conta e global

- **Status:** Aceita
- **Data:** 2026-12-28
- **Revê:** [ADR 0015](0015-llm-provider-gemini.md) (limite diário na tela de configurações, padrão de US$ 0,50)

## Contexto

Cada pessoa definia o próprio limite diário, e nada limitava a soma das contas. Isso servia para dois usuários conhecidos. Com convidados (F-22, [FRD](../accounts/frd-accounts.md)), quem paga é o operador, e quem gasta não pode decidir quanto.

O gasto acontece em dois processos: o worker, com as filas, e a `api`, com a avaliação da prática e o áudio sugerido ([ADR 0014](0014-postgres-queue-and-worker-service.md)). Os dois precisam obedecer ao mesmo limite e perceber quando ele muda.

## Decisão

- **Dois limites:** por conta, diário (padrão US$ 0,20), e global, mensal, somando todas as contas (padrão US$ 20,00). Dia e mês em Brasília ([ADR 0022](0022-account-time-zone.md)).
- **Os dois ficam no banco e só mudam pela CLI.** O da conta continua em `user_settings`; o global, na linha única de `service_limits`. A tela mostra só a porcentagem do dia.
- **O gasto é sempre somado de `provider_call_logs`**, sem contador próprio.
- **Uma regra só** decide se a IA está liberada, usada nas reservas das filas, antes de cada chamada e nas recusas da `api`. O resultado é `daily_limit` ou `paused`; `paused` cobre o global e o limite zero de uma conta, porque nenhum dos dois tem volta prevista.
- **Contas suspensas** saem das filas pela mesma regra.
- **Quem já tinha conta mantém o limite:** a migração grava o valor de quem usava o padrão antes de baixá-lo, e toda conta nova nasce com o seu gravado.

## Alternativas consideradas

- **Limite global em variável de ambiente:** exigiria reiniciar `api` e `worker` a cada mudança, e os dois poderiam divergir.
- **Contador do mês atualizado a cada chamada:** leitura mais barata, mas uma segunda fonte de verdade, com risco de divergir depois de uma falha. A soma mensal, com índice, são alguns milhares de linhas.
- **Reservar o custo antes da chamada:** impediria passar do limite, mas o custo só é conhecido depois. O excesso possível é de poucos centavos.
- **Só o limite do AI Studio:** derruba tudo com erro, sem mensagem adequada, e não distingue contas. Continua como última proteção.

## Consequências

- O limite pode ser passado pelas chamadas em curso no momento em que é atingido.
- Aumentar um limite, ou virar o período, retoma a fila sozinho, em segundos.
- Pausar a IA passa a ser um comando (`set-global-limit 0` ou `set-account-limit <email> 0`), e não mais uma opção na tela.
- Toda operação nova que gere custo precisa gravar em `provider_call_logs` e passar por essa regra.
- A trava mensal da franquia de áudio ([ADR 0017](0017-tts-google-cloud-chirp3.md)) continua à parte.
- Na entrega B, os registros de custo precisam sobreviver à exclusão da conta, ou o gasto do mês diminuiria.
