# FRD — Contas, convites e controle de acesso

> Item 7 do [Ciclo 1](../delivery-plan.md#ciclo-1--beta-fechado) do plano de entregas. Funcionalidade: **F-22**, promovida da ideia [I-13](../ideas.md#i-13--cadastro-com-o-google-e-recuperação-de-senha).
> Muda o [ADR 0003](../adr/0003-auth-password-server-side-sessions.md) (contas só pela CLI, sem OAuth) e o limite de gasto do [FRD do enriquecimento](../term-enrichment/frd-term-enrichment.md) (RF-017 e RF-018).
> Textos legais, em rascunho: [política de privacidade](privacy-policy.md) e [termos de uso](terms-of-use.md).
> Decisões tomadas com o usuário em 2026-12-27 e revistas em 2026-12-28, com os mockups: Google na entrega A, cadastro em três passos e textos legais adiados.

## 1. Visão Geral

Hoje só o operador cria contas, pela linha de comando. Não há como recuperar nem trocar a senha, e cada pessoa define o próprio limite de gasto com IA.

Esta funcionalidade prepara o app para o beta fechado: a pessoa convidada cria a conta sozinha, recupera a senha e pode excluir tudo, e o operador controla quem entra e quanto se gasta. Ela inclui dois ajustes pedidos junto: a escolha guiada dos interesses e a correção da tela Ofensiva.

**Conceitos:**

- **Operador**: quem administra o servidor e usa a CLI administrativa.
- **Convite**: link que permite criar contas, com prazo e quantidade de contas definidos.
- **IA**: tudo o que gera custo por uso: enriquecimento, tradução, material dos exercícios, avaliação de frases e geração de áudio.
- **Limite da pessoa** e **limite global**: gasto máximo de uma conta por dia e de todas as contas por mês.

### Entregas

| Entrega | Conteúdo | Requisitos |
|---|---|---|
| **A — Convite, Google e limites** | Convite, cadastro com senha ou Google, interesses, limites de custo, suspensão de conta, tela Ofensiva | RF-001 a RF-005, RF-007 a RF-012, RF-019 a RF-021 |
| **B — E-mail e exclusão** | Confirmação do e-mail, recuperação e troca de senha, exclusão da conta, alertas ao operador | RF-013 a RF-018 |
| **C — Textos legais** (adiada) | Política, termos e aceite | RF-006 |

Cada entrega termina em deploy. **O primeiro convite real só sai depois de A, B e da [F-23](../project-overview.md#f-23--reportar-problema-no-conteúdo).** A entrega C fica para antes de abrir o cadastro a qualquer pessoa: durante o beta fechado, ninguém aceita textos nem declara idade no app.

## 2. Atores

| Ator | Papel |
|---|---|
| Pessoa convidada | Abre o convite e cria a conta. |
| Usuário autenticado | Entra, troca a senha, escolhe interesses, vê o uso de IA, exclui a conta. |
| Visitante sem convite | Vê o login e o aviso de beta fechado. |
| Operador | Cria e cancela convites, define limites, suspende e exclui contas, recebe alertas. |
| Serviço de e-mail (externo) | Entrega as mensagens do app. |
| Google (externo) | Confirma a identidade de quem entra pela conta do Google. |

## 3. Requisitos Funcionais

### Entrega A — Convite e cadastro

**RF-001 — Gerenciar convites.** Pela CLI, o operador cria, lista e cancela convites. Ao criar, pode informar prazo, quantidade de contas e uma anotação (ex.: "Ana, inglês"). O link é mostrado só nesse momento. A lista traz anotação, prazo, situação, usos e as contas criadas com cada convite.

**RF-002 — Abrir o convite.** Um convite válido abre direto o cadastro; o login não tem opção de cadastrar. Um inválido mostra "Este convite não vale mais. Peça um novo a quem convidou você." e um botão para entrar.

**RF-003 — Criar a conta.** São três passos:
1. **Criar conta:** Google ou e-mail e senha. E-mail já usado e senha curta são avisados aqui.
2. **O que você vai estudar?:** idioma e nível, com a explicação de cada nível. A tela avisa que dá para adicionar outros idiomas e mudar o nível depois. A conta é criada ao concluir este passo, já com a sessão iniciada. O fuso é detectado como na F-26.
3. **Do que você gosta?:** os interesses (RF-004).

No passo 2, "Saiba mais" abre um painel com o que o nível influencia: as explicações dos termos (em português no A1 e no A2, no idioma estudado do B1 em diante) e o vocabulário das frases, mais avançado quanto maior o nível, com um exemplo no A2 e outro no C1. Ele também diz que qualquer termo pode ser adicionado, seja qual for o nível.

**RF-004 — Escolher interesses.** O terceiro passo é opcional: oferece temas para tocar e um campo livre. "Saiba mais" abre um painel que compara uma frase sem interesses e outra com um tema. "Pular" segue sem gravar nada.

Depois do terceiro passo, uma tela final comemora a conta criada, com "Boas-vindas!" e a mesma saudação no idioma do curso, e "Começar" leva ao início.

Os exemplos dos dois painéis são textos fixos do app, no idioma escolhido no passo 2 e com tradução em português.

**RF-005 — Interesses nas configurações.** A seção Interesses usa a mesma escolha de temas e o campo livre, e informa que a mudança vale para frases novas.

**RF-006 — Aceite dos textos legais (entrega C, adiada).** A política e os termos são páginas públicas, ligadas ao login, ao cadastro e às configurações. Quem já tem conta e ainda não aceitou a versão vigente vê, ao abrir o app, uma tela com os links e as opções de aceitar ou sair. Não usa o app sem aceitar.

**RF-007 — Visitante sem convite.** A tela de login informa que o app está em beta, só para convidados. Não há cadastro, pedido de convite nem lista de espera.

### Entrega A — Custo e acesso

**RF-008 — Limite da pessoa.** O operador define, pela CLI, o limite diário de cada conta. O campo "Limite diário (US$)" sai das configurações.

**RF-009 — Uso de IA nas configurações.** A pessoa vê o uso do dia em porcentagem do seu limite ("Uso de IA hoje: 40%"), sem valores em dólar.

**RF-010 — Limite global.** O operador define um limite mensal para a soma de todas as contas. Ao ser atingido, a IA para para todos (RN-010).

**RF-011 — Contas e gastos na CLI.** Um comando lista as contas com situação, convite de origem, limite, gasto do dia e do mês, e o total do mês em relação ao limite global.

**RF-012 — Suspender e reativar.** Pela CLI, o operador suspende e reativa uma conta (RN-012).

**Ajuste na tela Ofensiva.** Os três cartões do topo (ofensiva, recorde e total) alinham o conteúdo na vertical. O rodapé passa a dizer de quem é o horário, com o nome do fuso já usado na seção Lembretes: "O dia vira à meia-noite no horário do Amazonas."

### Entrega B — E-mail, senha e exclusão

**RF-013 — Confirmar o e-mail.** Depois do cadastro, a pessoa recebe um link de confirmação. Enquanto não confirma, um aviso discreto no app mostra o endereço e permite reenviar. Nada fica bloqueado.

**RF-014 — Esqueci minha senha.** O login leva a uma tela que pede o e-mail. A resposta é sempre a mesma: "Se houver uma conta com este e-mail, enviamos um link para criar uma nova senha." O link abre a tela de nova senha.

**RF-015 — Trocar a senha.** Nas configurações, a pessoa informa a senha atual e a nova.

**RF-016 — Redefinir pela CLI.** O operador redefine a senha de uma conta se o e-mail falhar.

**RF-017 — Excluir a conta.** Nas configurações, a pessoa vê o que será perdido, confirma com a senha e a conta é excluída na hora (RN-014). Volta ao login com uma confirmação e recebe um e-mail. O operador pode fazer o mesmo pela CLI, com uma confirmação explícita.

**RF-018 — Alertas ao operador.** O operador recebe um e-mail quando:
- o gasto do mês chega a 80% do limite global;
- o limite global é atingido;
- a franquia mensal de áudio acaba.

### Entrega A — Google

**RF-019 — Entrar com o Google.** "Continuar com o Google" aparece no login e no cadastro. Com a conta já ligada, a sessão começa direto.

**RF-020 — Criar a conta com o Google.** Com um convite válido, a pessoa se identifica no Google e segue para o passo 2 do cadastro, sem criar senha. Sem convite e sem conta, vê "O Nexo está em beta, só para convidados. Peça um convite para criar sua conta."

**RF-021 — Ligar a uma conta existente.** Se o e-mail do Google já tem conta com senha, o app pede essa senha uma única vez. Depois disso, as duas formas funcionam.

## 4. Regras de Negócio

### Convites e cadastro

**RN-001 — Validade do convite.** Todo convite tem prazo. O padrão é de 7 dias e 1 conta; o operador pode mudar os dois na criação (ex.: 30 dias e 5 contas). O prazo é só do link: as contas criadas não expiram.

**RN-002 — Consumo.** Um uso só é gasto quando a conta é criada. Abrir o link, ver a prévia numa conversa ou abandonar o cadastro antes do fim do passo 2 não consome nada.

**RN-003 — Cancelamento.** Cancelar impede novos cadastros na hora e não afeta contas já criadas.

**RN-004 — Convite inválido.** Vencido, esgotado, cancelado e inexistente mostram a mesma tela. A validade é conferida ao abrir e de novo ao concluir o cadastro.

**RN-005 — Uma conta por e-mail.** Maiúsculas e espaços nas pontas não diferenciam endereços. O cadastro com e-mail já usado avisa que a conta existe e oferece entrar; o convite não é gasto.

**RN-006 — Aceite (entrega C).** O aceite declara que a pessoa leu os textos e tem **18 anos ou mais**. Ficam gravadas a data e a versão. Uma mudança relevante nos textos pede novo aceite; correções de redação, não.

### Interesses

**RN-007 — Efeito dos interesses.** Eles orientam os temas das frases de exemplo e das frases de lacuna, quando o tema couber com naturalidade. Valem para todos os idiomas da conta e só para conteúdo gerado depois da mudança. Nada já pronto é refeito.

**RN-008 — Temas e campo livre.** Os temas vêm de uma lista fixa; o campo livre aceita o que não está nela. A IA recebe os dois juntos. O texto atual de quem já usa o app permanece no campo livre.

Lista inicial, a validar no mockup: viagens, tecnologia, trabalho, estudos, séries e filmes, música, livros, jogos, esportes, culinária, saúde, natureza, animais, arte, moda, notícias, família, ciência.

### Custo e acesso

**RN-009 — Limite da pessoa.** O padrão das contas novas é **US$ 0,20 por dia**. As contas existentes mantêm o limite que têm. Zero pausa a IA daquela conta. O dia do gasto continua sendo o de Brasília ([ADR 0022](../adr/0022-account-time-zone.md)).

**RN-010 — Limite global.** O padrão é **US$ 20 por mês**, no mês de Brasília, incluindo o gasto de contas já excluídas. A trava mensal da franquia de áudio continua à parte.

**RN-011 — O que para.** Com qualquer dos dois limites atingido, termos e materiais novos esperam na fila, e a prática de frases e os pedidos de nova geração são recusados. Revisão, ofensiva, captura e tudo o que já foi gerado continuam. A fila volta sozinha quando o período vira ou o limite aumenta. Se os dois limites estiverem atingidos, vale a mensagem do global. Uma conta com limite zero também vê a mensagem do global, porque a IA dela não volta sozinha.

| Limite | Mensagem |
|---|---|
| Da pessoa | "Você atingiu o limite diário de uso da IA. Seus termos novos ficam prontos a partir de amanhã." |
| Global | "A IA está em pausa por enquanto. Seus termos estão guardados e as revisões continuam." |

Na prática de frases, a mensagem fala da prática: "Você atingiu o limite diário de uso da IA. A prática volta amanhã." e "A IA está em pausa por enquanto. A prática volta em breve."

**RN-012 — Conta suspensa.** A suspensão encerra as sessões, impede o login e pausa a IA e os lembretes, sem apagar dados. "Sua conta está suspensa. Fale com quem convidou você." só aparece para quem acertou a senha ou se identificou pelo Google; com a senha errada, a resposta é a de sempre. Reativar devolve tudo como estava, e a pessoa entra de novo.

**RN-013 — Alertas.** Cada alerta sai uma vez por mês. Se o operador aumentar o limite global, os alertas de 80% e de 100% voltam a valer para o novo valor. O limite de uma pessoa não gera e-mail; aparece na CLI. O endereço do operador fica na configuração do servidor, fora do repositório.

### Exclusão

**RN-014 — O que é apagado.** A exclusão é imediata e sem volta:

| Dado | Destino |
|---|---|
| Perfil, idiomas, configurações, termos, revisões, frases, ofensiva, sessões, lembretes, aceites e ligação com o Google | Apagados na hora |
| Áudios gerados e gravações de voz | Apagados na hora; não fazem parte do backup |
| Registros de custo | Mantidos sem vínculo com a pessoa: data, operação, modelo, quantidades, tempo e valor. Perdem a ligação com a conta e com o termo, e o texto de erro |
| Backups criptografados | Expiram sozinhos: diários em 14 dias, mensais em 186 dias |

Os registros de custo ficam porque o limite global e a franquia de áudio somam o mês inteiro: apagá-los liberaria gasto que já ocorreu.

**RN-015 — Depois da exclusão.** O e-mail fica livre para outra conta, que exige novo convite. O uso do convite original não é devolvido. Um processamento de IA em andamento é descartado, mas o seu custo é registrado sem vínculo.

### Senha e links por e-mail

**RN-016 — Senha.** Mínimo de 8 caracteres, como hoje.

**RN-017 — Link de nova senha.** Vale 1 hora e funciona uma vez. Um novo pedido anula o anterior. Abrir o link não o gasta; só concluir a troca. Concluir encerra as sessões em todos os aparelhos, confirma o e-mail e leva ao login.

**RN-018 — Link de confirmação.** Vale 7 dias, e reenviar anula o anterior. A confirmação exige um toque na página aberta, porque programas de e-mail abrem links sozinhos.

**RN-019 — Troca com a sessão iniciada.** Encerra as sessões dos outros aparelhos e mantém a atual. Também anula um link de nova senha pendente.

**RN-020 — Limite de tentativas.** Login, cadastro, pedido de nova senha, reenvio e confirmação por senha têm limite de tentativas. Nos envios de e-mail, o limite também vale por endereço, para ninguém ser inundado de mensagens. Atingi-lo no pedido de nova senha não muda a resposta da tela.

**RN-021 — Conta suspensa e senha.** Um pedido de nova senha para conta suspensa mostra a resposta de sempre e não envia nada.

### Google

**RN-022 — Identidade.** Depois de ligada, a conta é reconhecida pelo identificador do Google, não pelo e-mail, que pode mudar. O app só aceita endereço que o Google informe como verificado; ele já entra confirmado. Pede só identificação e e-mail: nome, foto e contatos não são guardados.

**RN-023 — Ligação segura.** O e-mail igual nunca basta para entrar numa conta com senha; é preciso informá-la (RF-021). Assim, quem cadastrou antes o endereço de outra pessoa não fica com acesso à conta dela. Quem não sabe a senha usa "Esqueci minha senha", que encerra as outras sessões (a partir da entrega B).

**RN-024 — Conta só com Google.** A partir da entrega B, pode criar uma senha por "Esqueci minha senha". Enquanto não tiver uma, confirma a exclusão identificando-se de novo no Google, e "Trocar senha" dá lugar a "Criar senha", pelo mesmo link por e-mail.

## 5. Dados de Entrada

| Campo | Tipo | Obrigatório | Validação | Origem |
|---|---|---|---|---|
| Convite: prazo | dias | sim | 1 ou mais; padrão 7 | operador |
| Convite: contas | número | sim | 1 ou mais; padrão 1 | operador |
| Convite: anotação | texto curto | não | só o operador vê | operador |
| E-mail | texto | sim | formato válido, único | pessoa ou Google |
| Senha | texto | sim, exceto com o Google | 8 caracteres ou mais | pessoa |
| Idioma de estudo | escolha | sim | idiomas disponíveis no app | pessoa |
| Nível | escolha | sim | A1 a C2 | pessoa |
| Aceite (entrega C) | sim/não | sim | precisa ser "sim" | pessoa |
| Temas de interesse | lista | não | só temas da lista | pessoa |
| Interesses, campo livre | texto | não | até 500 caracteres | pessoa |
| Limite da pessoa | US$ por dia | sim | 0 a 10; padrão 0,20 | operador |
| Limite global | US$ por mês | sim | 0 ou mais; padrão 20 | operador |
| E-mail do operador | texto | sim, a partir da B | formato válido | configuração do servidor |

## 6. Estados e Transições

**Convite**

| Estado | Evento | Próximo |
|---|---|---|
| Válido | Conta criada, ainda com usos | Válido |
| Válido | Conta criada no último uso | Esgotado |
| Válido | Prazo vence | Vencido |
| Válido | Operador cancela | Cancelado |

Esgotado, vencido e cancelado são finais: cria-se outro convite.

**Conta**

| Estado | Evento | Próximo |
|---|---|---|
| Ativa | Operador suspende | Suspensa |
| Suspensa | Operador reativa | Ativa |
| Ativa | Pessoa ou operador exclui | Excluída |
| Suspensa | Operador exclui | Excluída |

Confirmação do e-mail e aceite dos textos são independentes desse estado. A partir da entrega C, a falta do aceite impede o uso.

**Entrar com o Google**

| Situação | Resultado |
|---|---|
| Google já ligado a uma conta | Entra |
| E-mail tem conta com senha, ainda não ligada | Pede a senha, liga e entra; não gasta convite |
| E-mail tem conta já ligada a outro Google | Recusa com o aviso de falha; a ligação existente não muda |
| Sem conta, com convite válido | Segue para idioma e nível (passo 2) |
| Sem conta, sem convite válido | Aviso de beta fechado |
| Conta suspensa | Aviso de conta suspensa |

## 7. Edge Cases e Tratamento de Erros

| Cenário | Comportamento |
|---|---|
| Duas pessoas concluem ao mesmo tempo o último uso | Uma conta é criada; a outra pessoa vê a tela de convite inválido |
| Convite vence ou é cancelado durante o preenchimento | Tela de convite inválido ao concluir |
| Convite aberto por quem já está com a sessão iniciada | O app avisa que a pessoa já tem conta e oferece ir ao início; o convite não é gasto |
| Fecha o app no passo dos interesses | A conta já existe; na próxima vez, vai ao início |
| E-mail digitado errado no cadastro | O aviso de confirmação mostra o endereço. A troca de e-mail está fora do escopo: a pessoa exclui a conta e se cadastra com outro convite, ou fala com o operador |
| Link de nova senha ou de confirmação vencido, usado ou anulado | "Este link não vale mais." com a opção de pedir outro |
| Link de confirmação aberto com o e-mail já confirmado | Informa que o e-mail está confirmado |
| Serviço de e-mail fora do ar no cadastro | A conta é criada; o aviso permite reenviar |
| Serviço de e-mail fora do ar na recuperação | A tela responde como sempre; a falha fica registrada para o operador, sem o endereço |
| Falha no envio do e-mail de exclusão ou de um alerta | A exclusão vale mesmo assim; o alerta é tentado de novo |
| Senha errada na exclusão ou na troca | Mensagem no campo; nada muda |
| Falha ao apagar arquivos na exclusão | A conta já não existe para a pessoa; os arquivos que sobrarem são removidos depois, sem ação dela |
| Excluir com o app aberto em outro aparelho | O outro aparelho volta ao login na próxima ação |
| Gasto em andamento quando o limite é atingido | A chamada termina; o limite pode ser passado por essa diferença |
| Limite de custo zero | Uso mostrado como "IA em pausa", sem porcentagem |
| Pessoa cancela a tela do Google ou o Google falha | Volta à tela em que estava, com a opção de tentar de novo ou usar a senha |
| Login do Google não volta para a PWA instalada | O botão não aparece no app instalado; continua no navegador (§9) |
| Backup antigo restaurado | Contas excluídas depois dele voltam a existir (§8) |

## 8. Fora do Escopo

- Tela de administração: tudo do operador é pela CLI.
- Pedido de convite, lista de espera e landing page (I-19).
- Relatório de uso por funcionalidade e painel ([I-16](../ideas.md#i-16--monitoramento-de-uso-e-custo)); aqui entra só o gasto por conta.
- **Refazer exclusões depois de restaurar um backup.** Registrado para quando houver mais usuários: guardar fora do backup o código interno das contas excluídas e repetir a exclusão após restaurar.
- Trocar o e-mail da conta e desligar o Google de uma conta.
- Verificação em duas etapas, lista de sessões e aviso de novo acesso.
- Exportação dos dados pelo app: um pedido é atendido à mão.
- Lembretes por e-mail (deixados pela F-25 para reavaliar aqui) e qualquer e-mail de divulgação.
- Menores de 18 anos.
- Refazer frases já geradas quando os interesses mudam.

## 9. Premissas e Dependências

- **Contas existentes:** as duas mantêm senha, dados e limite. Na entrega B, veem o aviso para confirmar o e-mail. A criação de conta pela CLI continua, para desenvolvimento e emergências.
- **Custo de referência:** cerca de US$ 0,003 por termo com todos os materiais e de US$ 0,001 a 0,002 por frase avaliada ([ADR 0015](../adr/0015-llm-provider-gemini.md)). Dez termos e dez frases por dia dão perto de US$ 1,50 por mês. O limite de gasto do AI Studio continua como última proteção.
- **Serviço de e-mail:** Resend, no plano grátis: [3.000 mensagens por mês, até 100 por dia](https://resend.com/docs/knowledge-base/account-quotas-and-limits), com domínio próprio. Exige registros no DNS de `gbs-software.com.br`. O envio não depende de haver uma caixa de entrada no domínio.
- **Google na PWA do Android:** não encontramos documentação oficial que garanta a volta ao app instalado. A entrega A começa por um teste num aparelho real; o resultado decide se o botão aparece nele. No iPhone, o ADR 0003 registra que o login valeria só no navegador.
- **Projeto no Google em modo de teste:** enquanto os textos legais estiverem adiados, o projeto fica em "Testing". Pedindo só identificação e e-mail, [não há aviso nem cadastro prévio de cada pessoa](https://support.google.com/cloud/answer/15549945?hl=en). Passar para "In production" exige [o link da política de privacidade](https://support.google.com/cloud/answer/15549049?hl=en), e mostrar o nome e o logo do Nexo na tela do Google exige a verificação da marca; os dois ficam para a entrega C.
- **Textos legais:** adiados para a entrega C; os rascunhos ficam no repositório, a validar pelo usuário. Não substituem a revisão de um advogado, sobretudo se o app virar comercial.
- **Mockups:** todas as telas novas ou alteradas são desenhadas e aprovadas antes da implementação: convite inválido, cadastro, interesses (cadastro e configurações), aviso no login, uso de IA e limites atingidos, Ofensiva e Google (aprovados em 2026-12-28, em [mockups.md](../redesign/mockups.md)); faltam recuperação e troca de senha, confirmação de e-mail e exclusão.
- **ADRs novos:** [cadastro e identidade](../adr/0023-invite-signup-google-identity.md) e [limites de gasto](../adr/0024-ai-spending-limits.md), registrados com o [blueprint da entrega A](blueprint-accounts.md); envio de e-mail, na entrega B.

## 10. Critérios de Aceite

**Entrega A**

1. Um convite padrão cria uma conta e deixa de valer; um de 5 contas cria exatamente 5, mesmo com cadastros simultâneos.
2. Vencido, esgotado, cancelado e inexistente mostram a mesma tela, e abrir o link sem concluir o passo 2 não gasta o convite.
3. Quem escolhe coreano no cadastro começa no curso de coreano, no nível informado, e vê os exemplos de "Saiba mais" em coreano, com tradução.
4. Os temas escolhidos chegam à IA nas frases novas, e o texto de interesses das contas atuais é preservado.
5. Nenhuma tela ou chamada permite à pessoa mudar o próprio limite.
6. Com o limite da pessoa atingido, só a IA dela para; com o global, a de todos. Revisar e capturar continuam nos dois casos.
7. Uma conta suspensa perde o acesso na hora em todos os aparelhos e não recebe lembretes; reativada, está intacta.
8. Os três cartões da Ofensiva ficam alinhados, e o rodapé mostra o fuso da conta.
9. Com o e-mail de uma conta com senha, o Google só entra depois de informada essa senha, e nas vezes seguintes entra direto.
10. Sem convite, o Google não cria conta.
11. O login com o Google foi testado num Android com o app instalado, e o botão aparece só onde funciona.

**Entrega B**

12. A resposta de "Esqueci minha senha" é igual para e-mail com e sem conta.
13. O link de nova senha funciona uma vez, vence em 1 hora e encerra as sessões abertas.
14. A pessoa usa o app sem confirmar o e-mail, e o aviso some ao confirmar.
15. Depois da exclusão, não resta no banco nem no armazenamento de arquivos dado ligado à pessoa, e o gasto do mês não muda.
16. Os alertas de 80%, de 100% e da franquia chegam ao operador uma vez cada.

**Entrega C**

17. As contas só usam o app depois do aceite, com data e versão gravadas.

## 11. Questões em Aberto

1. **E-mail de contato público**, citado na política e nos termos. Decidir e criar antes da entrega C; ainda não há caixa de entrada no domínio.
2. **Google no app instalado:** depende do teste que abre a entrega A.
