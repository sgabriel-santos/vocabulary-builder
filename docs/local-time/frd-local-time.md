# FRD — Horário local

> Item 6 do [Ciclo 1](../delivery-plan.md#ciclo-1--beta-fechado) do plano de entregas. Funcionalidade: **F-26**.
> Altera a definição de "dia" da revisão ([FRD](../spaced-repetition/frd-spaced-repetition.md), RN-010), da ofensiva ([FRD da repaginação](../redesign/frd-redesign.md), [ADR 0020](../adr/0020-study-days-recorded.md)) e dos lembretes ([FRD](../reminders/frd-reminders.md), RN-003).
> Decisões tomadas com o usuário em 2026-12-27.

## 1. Visão Geral

O app usa o horário de Brasília para tudo, e os dois usuários atuais moram em Manaus, uma hora atrás. Para eles, o dia vira às 23h, e o lembrete marcado para as 12h chega às 11h, sem que nenhuma tela explique o motivo.

Com esta funcionalidade, cada conta tem o seu fuso, detectado pelo celular, e tudo o que depende de "hoje" passa a segui-lo.

**Conceitos:**

- **Fuso da conta**: a região de horário usada nos cálculos daquele usuário, como a de Manaus. É a região, e não a diferença em horas, para acompanhar mudanças como o horário de verão.
- **Dia**: vai da meia-noite à meia-noite no fuso da conta. Substitui o "dia de Brasília" dos documentos citados acima.
- **Celular**: celular ou tablet, com o app instalado ou no navegador, pelo mesmo critério dos lembretes (F-25).

## 2. Atores

| Ator | Papel |
|---|---|
| Usuário autenticado | Abre o app; vê o fuso em uso na seção Lembretes. Não configura nada. |
| Aparelho | Informa o fuso configurado nele. |
| Sistema | Guarda o fuso da conta e o usa nos cálculos do dia e nos lembretes. |

## 3. Requisitos Funcionais

**RF-001 — Detectar o fuso.** Ao abrir o app ou voltar a ele com a sessão iniciada, o aparelho informa o seu fuso se ele for diferente do da conta. A RN-002 define quando a conta muda. Não há pergunta nem aviso ao usuário.

**RF-002 — Dia de estudo no fuso da conta.** Seguem o dia do usuário:

- dias estudados, ofensiva, recorde e a faixa de dias mostrada na tela inicial;
- limites diários de cartões novos e de revisões, e os contadores do dia;
- cartões que vencem hoje e a contagem para amanhã;
- prazos mostrados em dias, como a próxima revisão de um termo.

**RF-003 — Lembretes na hora local.** O lembrete diário sai no horário escolhido, e o da ofensiva, às 21h30, ambos no fuso da conta. As contagens em dias dos avisos e das ofertas também seguem esse fuso.

**RF-004 — Mostrar o fuso.** A seção Lembretes das configurações mostra o fuso da conta numa linha discreta, como "Horário do Amazonas" (RN-008), logo abaixo de "Horário". Ela aparece com os lembretes ligados; desligados, não há horário a explicar.

**RF-005 — Atualizar as telas.** Quando o fuso da conta muda, os dados do dia que estão na tela são atualizados, sem recarregar o app e sem interromper uma sessão de revisão em andamento.

## 4. Regras de Negócio

**RN-001 — Um fuso por conta.** Vale para todos os idiomas e aparelhos da conta. Enquanto nenhum aparelho o informar, vale o de Brasília.

**RN-002 — Quem muda o fuso.**

| Aparelho | Conta sem fuso | Conta com fuso |
|---|---|---|
| Celular | Define | Substitui |
| Computador | Define | Não altera |

O computador não substitui porque o relógio dele pode estar em outro fuso, por exemplo num equipamento de empresa. Com dois celulares em fusos diferentes, vale o último que abriu o app ou voltou a ele.

**RN-003 — O passado não muda.** Dias já estudados ficam como foram gravados; nada é recalculado quando o fuso muda, nem na primeira detecção. O que ainda não foi gravado, como o vencimento de um cartão, passa a ser lido no fuso novo.

**RN-004 — Desfazer.** Desfazer uma nota desconta do mesmo dia em que ela foi contada, mesmo que o fuso tenha mudado entre as duas ações.

**RN-005 — Horário do lembrete.** O horário escolhido é mantido em número: 19h continua 19h, agora no fuso novo. Não há conversão, nem na primeira detecção.

**RN-006 — Lembretes quando o fuso muda.** Mudar o fuso equivale a mudar o horário (F-25): se o horário já passou no fuso novo, o próximo aviso fica para o dia seguinte. Continua valendo no máximo um aviso de cada tipo por dia do usuário.

**RN-007 — O que continua em Brasília.** São controles da operação, iguais para todas as contas:

- limite diário de gasto com IA e com áudio;
- franquia mensal de áudio;
- novas tentativas automáticas de geração de conteúdo que recomeçam a cada dia.

**RN-008 — Nome do fuso.** O texto usa o nome habitual do fuso em português, sem a palavra "Padrão": "Horário do Amazonas" para Manaus, "Horário de Brasília" para São Paulo, Belém ou Recife. Regiões com o mesmo fuso podem mostrar o mesmo nome. Sem um nome conhecido, mostra a diferença para o horário universal, como "Horário UTC−4". A linha mostra o fuso **da conta**, também no computador.

**RN-009 — Privacidade.** Só a região de horário é guardada. O app não pede nem usa a localização do aparelho. O dado pertence à conta e é apagado com ela.

## 5. Dados de Entrada

| Campo | Tipo | Obrigatório | Validações | Origem |
|---|---|---|---|---|
| Fuso | Identificador de região (padrão IANA, como `America/Manaus`) | Sim | Precisa ser uma região conhecida pelo sistema | Configuração do aparelho |
| Tipo de aparelho | Celular ou computador | Sim | Um dos dois valores | Aparelho |

## 6. Estados e Transições

| Fuso da conta | Evento | Resultado |
|---|---|---|
| Não definido (usa Brasília) | Qualquer aparelho informa um fuso válido | Definido |
| Definido | Celular informa outro fuso | Substituído |
| Definido | Computador informa outro fuso | Sem mudança |
| Qualquer | Aparelho informa o mesmo fuso ou um inválido | Sem mudança |

Um fuso definido não volta a ficar indefinido.

## 7. Edge Cases e Tratamento de Erros

| Cenário | Comportamento |
|---|---|
| Conta que ainda não abriu a versão nova | Tudo continua em Brasília, inclusive os lembretes |
| Fuso ausente ou desconhecido | Ignorado; a conta mantém o que tinha, sem mensagem de erro |
| Sem rede ao informar o fuso | Nova tentativa na próxima vez que o app abrir ou voltar a ele, sem mensagem de erro |
| Fuso muda no meio de uma sessão de revisão | A sessão continua; as notas seguintes contam no dia do fuso novo |
| Mudança para oeste: o dia atual já tinha acabado no fuso antigo | O dia do calendário se repete. O que já foi estudado nele continua contando, e nenhum aviso já enviado se repete |
| Dia estudado que ainda não chegou no fuso novo | Só entra na ofensiva quando esse dia chegar; ele já começa como estudado e não recebe lembrete |
| Mudança para leste que pula um dia do calendário | O dia pulado conta como não estudado e pode encerrar a ofensiva. Aceito, por ser raro |
| Viajante que não abre o app no destino | Continua no fuso anterior até abrir |
| Celular com fuso configurado à mão, diferente do local | Vale o configurado no aparelho |
| Horário de verão começa ou termina | O dia pode ter 23 ou 25 horas; o lembrete sai no horário escolhido, uma única vez |

Exemplos, com a conta em Manaus:

| Situação | Hoje | Com a F-26 |
|---|---|---|
| Estuda às 23h30 de sábado | Conta no domingo | Conta no sábado |
| Lembrete marcado para 19h | Chega às 18h | Chega às 19h |
| Aviso da ofensiva | Chega às 20h30 | Chega às 21h30 |

## 8. Fora do Escopo

- Escolher o fuso manualmente. O usuário corrige pelo relógio do celular.
- Escolher a hora em que o dia vira: continua sendo a meia-noite.
- Fuso ou horário por idioma de estudo.
- Proteger a ofensiva em viagens.
- Recalcular dias já estudados.
- Avisar o usuário de que o fuso mudou.

## 9. Premissas e Dependências

- **Usuários atuais:** duas contas, ambas em Manaus e com Android. Depois da mudança, quem compensou a diferença ajusta o horário do lembrete uma vez.
- **Lembretes (F-25):** em produção desde 2026-12-27. Esta funcionalidade tira "Fuso diferente do de Brasília" do fora do escopo de lá.
- **Mockup:** linha da seção Lembretes aprovada em 2026-12-27 (proposta A, [mockups](../redesign/mockups.md)).
- **ADRs:** o "dia de Brasília" aparece nos ADRs 0016 e 0020; o blueprint define como registrar a mudança.
- **Política de privacidade (F-22):** deve citar o fuso entre os dados guardados.

## 10. Critérios de Aceite

1. Numa conta em Manaus, uma nota dada às 23h30 conta no mesmo dia, e os limites diários recomeçam à meia-noite de Manaus.
2. O lembrete marcado para 19h chega às 19h de Manaus, e o da ofensiva, às 21h30.
3. Abrir o app no celular em outro fuso muda o fuso da conta; abrir no computador não muda o que o celular definiu.
4. Uma conta que não abriu a versão nova se comporta como antes.
5. A primeira detecção não altera os dias já estudados nem o número do horário do lembrete.
6. Mudar o fuso não gera dois avisos do mesmo tipo no mesmo dia.
7. Desfazer uma nota depois de mudar o fuso desconta do dia certo.
8. Os limites de gasto e a franquia de áudio continuam virando à meia-noite de Brasília.
9. Com os lembretes ligados, a seção Lembretes mostra "Horário do Amazonas" no celular e no computador.
10. Validado em produção, no Android, com uma conta em Manaus.

## 11. Questões em Aberto

Nenhuma.
