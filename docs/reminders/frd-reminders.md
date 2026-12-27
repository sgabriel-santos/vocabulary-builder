# FRD — Lembretes por notificação

> Item 5 do [Ciclo 1](../delivery-plan.md#ciclo-1--beta-fechado) do plano de entregas. Funcionalidade: **F-25**, promovida da ideia [I-17](../ideas.md#i-17--lembretes-por-notificação-no-celular).
> Depende da ofensiva ([FRD da repaginação](../redesign/frd-redesign.md), [ADR 0020](../adr/0020-study-days-recorded.md)), da revisão ([FRD](../spaced-repetition/frd-spaced-repetition.md)) e dos idiomas ([FRD](../multi-language/frd-multi-language.md)).
> Decisões tomadas com o usuário em 2026-12-26.

## 1. Visão Geral

O app só ajuda quem volta todo dia, e hoje nada lembra o usuário de voltar. Esta funcionalidade envia notificações ao celular em quatro situações: ainda não há nenhum termo, falta estudar hoje, a ofensiva termina hoje e o usuário parou de estudar.

O próprio app oferece os lembretes, no momento em que eles fazem sentido. As configurações servem para mudar o horário ou desligar, não para descobrir que o recurso existe.

**Conceitos:**

- **Dia** e **dia estudado**: os do ADR 0020. O dia é o de Brasília; ele é estudado com ao menos uma nota ou uma frase avaliada, em qualquer idioma.
- **Oferta**: a tela ou o botão do app que propõe os lembretes, antes do pedido do sistema.
- **Pedido do sistema**: a janela do navegador ou do Android que concede a permissão. Uma recusa ali é difícil de reverter.
- **Aparelho registrado**: celular ou tablet com permissão concedida e ligado à conta.

> **F-26:** o "dia de Brasília" deste documento passou a ser o dia no fuso da conta ([FRD](../local-time/frd-local-time.md)).

## 2. Atores

| Ator | Papel |
|---|---|
| Usuário autenticado | Aceita ou recusa a oferta, recebe os avisos, muda o horário e desliga. |
| Sistema | Decide, em cada horário, se há aviso, qual é e com que texto; envia aos aparelhos registrados. |
| Serviço de push (externo) | Entrega a notificação. É o do navegador do aparelho. |

## 3. Requisitos Funcionais

### Oferta

**RF-001 — Início sem termos.** Na tela de primeiros passos, quem não tem nenhum termo na conta vê, junto de "Adicionar primeiro termo", a opção "Me lembre mais tarde". Tocar nela abre o pedido do sistema. Com a permissão concedida, a opção dá lugar a uma confirmação com o horário do aviso.

**RF-002 — Fim da primeira sessão.** Na tela de fim da sessão de revisão, depois da comemoração, um painel sobe da parte de baixo e oferece lembrar no dia seguinte, com "Quero o lembrete" e "Agora não" (momento na RN-017). Só a primeira opção abre o pedido do sistema. Quem já usa o app vê a oferta no fim da próxima sessão.

**RF-003 — Segunda oferta.** Quem não ativou na primeira oferta recebe uma segunda, também no fim de uma sessão, com ofensiva de 3 dias ou mais e ao menos 3 dias depois da primeira. Não há terceira.

**RF-004 — Outro celular.** Se a conta já tem lembretes ligados e o usuário entra em outro celular, a oferta aparece uma vez nesse aparelho, no fim de uma sessão, com o título "Quer os lembretes neste celular também?".

### Avisos

**RF-005 — Primeira palavra.** Conta sem termos recebe um convite para adicionar o primeiro (RN-004).

**RF-006 — Lembrete diário.** Quem tem termos e ainda não estudou no dia é lembrado no horário escolhido (RN-005).

**RF-007 — Ofensiva em perigo.** Quem tem ofensiva de 2 dias ou mais e ainda não estudou no dia é avisado à noite (RN-006).

**RF-008 — Volta após ausência.** Quem parou de estudar recebe dois avisos espaçados e depois mais nenhum (RN-007).

**RF-009 — Toque no aviso.** Abre o app, ou traz para a frente o que já está aberto, na tela certa:

| Aviso | Destino |
|---|---|
| Primeira palavra | Adicionar termo |
| Lembrete diário | Revisão, se houver cartões; senão, prática ou início, conforme a RN-005 |
| Ofensiva em perigo | Revisão, se houver cartões; senão, prática, se houver termos para praticar; senão, início |
| Volta após ausência | Início |

Sem sessão válida, o login vem antes e leva ao mesmo destino.

### Configurações

**RF-010 — Ajustar e desligar.** Uma seção "Lembretes" permite ligar, desligar e escolher o horário do lembrete diário. Ela também mostra a situação do aparelho em uso: recebendo, ainda não ativado (com botão para ativar), bloqueado (com a instrução para desbloquear) ou sem suporte.

O liga/desliga e o horário valem ao salvar, como o resto da tela. Ligar num celular ainda sem permissão abre o pedido do sistema no mesmo toque em "Salvar". O botão para ativar o aparelho age na hora.

## 4. Regras de Negócio

**RN-001 — Quem já estudou não é avisado.** A verificação é feita na hora do envio. Vale para todos os avisos.

**RN-002 — Limite diário.** No máximo dois avisos por dia por conta: um no horário do lembrete e, se ainda não houve estudo, o da ofensiva. Nunca dois do mesmo tipo no mesmo dia.

**RN-003 — Horários.** O lembrete sai às **19h** por padrão. O usuário pode escolher de 6h a 21h, de 30 em 30 minutos. A ofensiva sai às **21h30**, fixo. Primeira palavra e volta após ausência usam o horário do lembrete. Tudo no horário de Brasília.

**RN-004 — Primeira palavra.** Vale para a conta sem termos em nenhum idioma e que nunca estudou. O primeiro aviso sai no primeiro horário de lembrete depois da ativação (no mesmo dia, se ainda não passou); os outros, no 3º e no 7º dia, contando esse como o 1º. Depois, silêncio. Adicionar um termo encerra a sequência.

**RN-005 — Lembrete diário.** O conteúdo segue o idioma ativo, nesta ordem:
1. há cartões na meta do dia: cita a quantidade e leva à revisão;
2. não há cartões, mas há termos para praticar: sugere escrever frases e leva à prática;
3. nenhum dos dois: convite genérico, que leva ao início.

A quantidade é a que a tela inicial mostraria, já com os limites diários.

**RN-006 — Ofensiva em perigo.** Exige estudo ontem, ofensiva de 2 dias ou mais e nenhum estudo hoje. Não depende de haver cartões. Com o lembrete marcado para 20h ou mais tarde, os dois ficariam colados: sai um só, no horário do lembrete e com o texto da ofensiva.

**RN-007 — Ausência.** Conta os dias desde a referência: o último dia estudado; para quem tem termos e nunca estudou, desde o dia em que adicionou o primeiro. Se os lembretes foram ativados depois dessa data, conta desde a ativação.

| Dias desde a referência | Aviso no horário do lembrete |
|---|---|
| 0 a 2 | Lembrete diário |
| 3 | Volta após ausência |
| 4 a 6 | Nenhum |
| 7 | Volta após ausência |
| 8 ou mais | Nenhum |

O dia 0 é o de quem adicionou o primeiro termo ou ativou os lembretes hoje e ainda não estudou. Voltar a estudar reinicia a contagem, e religar os lembretes também.

**RN-008 — Vários idiomas.** Os avisos são da conta, não do curso: um só, qualquer que seja o número de idiomas. O texto cita o idioma ativo.

**RN-009 — Textos.** Cada tipo tem ao menos três variações, usadas em rodízio: todas saem antes de alguma se repetir. A exceção é a ofensiva sem cartões nem termos para praticar, que tem um texto só. O tom é de convite: sem culpa, ameaça ou drama. O texto não mostra termos nem frases do usuário, porque aparece na tela bloqueada.

**RN-010 — Pedido do sistema.** Só abre a partir de um toque do usuário numa oferta ou nas configurações. Nunca ao abrir o app.

**RN-011 — Quando não oferecer.** Não há oferta quando:
- o navegador não tem suporte ou a permissão está bloqueada;
- o usuário desligou os lembretes nas configurações;
- o aparelho é um computador (§8).

O "Me lembre mais tarde" do início não conta como oferta para o limite da RF-003. Sair da tela sem escolher equivale a "Agora não".

**RN-012 — Resposta ao pedido do sistema.** Concedida: o aparelho é registrado e os lembretes ficam ligados. Negada: o app não insiste, e a oferta fecha sem mensagem. Fechada ou expirada sem escolha: conta como a oferta feita; se a permissão for concedida depois pelo navegador, o aparelho é registrado.

**RN-013 — Aparelho e conta.** O horário e o liga/desliga são da conta; a permissão é de cada aparelho. Todos os aparelhos registrados recebem o aviso. Sair da conta retira o registro do aparelho. Se outra conta entrar nele, o aparelho passa a ser só dela, e só depois que ela aceitar. Quem volta à mesma conta no mesmo aparelho, com a permissão ainda concedida, recebe os avisos de novo sem outra pergunta.

**RN-014 — Atraso e validade.** Se o envio atrasar, o aviso ainda sai por até 1 hora; depois, é descartado. Um aviso não entregue (celular desligado ou sem rede) perde a validade: o do horário do lembrete, às 21h30; o da ofensiva, no fim do dia.

**RN-015 — Sem duplicar.** Na dúvida sobre um envio ter saído, ele não é repetido: perder um aviso é melhor que mandar dois.

**RN-016 — Sem depender da IA.** Os textos são fixos, sem custo de IA. Filas de enriquecimento ou de áudio não podem atrasar os avisos além da tolerância da RN-014.

**RN-017 — Momento do painel.** O painel nunca cobre a comemoração:
- com comemoração, sobe 3 segundos depois de a tela aparecer, com o som e o confete já terminados;
- sem comemoração (sessão extra ou "reduzir movimento" ligado), sobe depois de 1,5 segundo;
- se o usuário tocar num botão da tela antes disso, o painel abre na hora e, depois da resposta, o app segue para o destino escolhido.

**RN-018 — Ícone.** A notificação mostra a logo colorida do app ao lado do texto. O ícone pequeno, que o Android reduz a uma silhueta de uma cor, é um balão com o "n", como no favicon.

**RN-019 — App em uso.** Se o app estiver aberto e em foco no aparelho na hora do aviso, a notificação não aparece nele. Em segundo plano ou com a tela bloqueada, aparece. O aviso ocultado conta como enviado e não é repetido.

### Textos iniciais

Título em negrito, seguido do corpo. "Inglês" é o idioma ativo; os números são exemplos.

| Tipo | Variações |
|---|---|
| Primeira palavra | **Que palavra em inglês você quer aprender?** Adicione a primeira e comece a praticar. |
| | **Ouviu algo que não entendeu?** Guarde aqui e a gente te ajuda a lembrar. |
| | **Vamos começar seu vocabulário?** Sua primeira palavra leva menos de um minuto. |
| Diário, com cartões | **12 cartões esperando por você** Vamos estudar um pouco de inglês? |
| | **Uns minutinhos de inglês hoje?** Seus 12 cartões estão prontos. |
| | **Hora do inglês** 12 cartões para hoje. |
| Diário, sem cartões | **Revisões em dia!** Que tal escrever uma frase em inglês? |
| | **Hoje não há cartões** Bom momento para usar o que você já aprendeu. |
| | **Uma frase em inglês hoje?** Suas palavras já estão prontas. |
| Diário, genérico | **Uns minutinhos de inglês hoje?** Veja por onde continuar. |
| | **Viu alguma palavra nova hoje?** Guarde no Nexo antes de esquecer. |
| | **Que tal um pouco de inglês agora?** Adicione uma palavra que você ouviu por aí. |
| Ofensiva | (a) **Sua ofensiva de 8 dias termina hoje** Revise pelo menos um cartão para continuar. |
| | (b) **Você já estudou 8 dias seguidos** Ainda dá tempo de manter a ofensiva hoje. |
| | (c) **Falta pouco para 9 dias de ofensiva** Faça uma revisão rápida e chegue lá hoje. |
| Volta | **Suas palavras estão te esperando** Que tal uma revisão curta? |
| | **Dá para recomeçar com pouco** Alguns minutos de inglês já ajudam. |
| | **Bora retomar o inglês?** Comece com um cartão. |

- **Ofensiva sem cartões a revisar:** o corpo de (a) vira "Escreva uma frase em inglês para continuar." e o de (c), "Escreva uma frase em inglês e chegue lá hoje.", com destino na prática. Sem termos para praticar, sai sempre (b).
- **Singular:** "1 cartão esperando por você", "Seu cartão está pronto", "1 cartão para hoje".
- **Evolução:** os textos ficam reunidos num só lugar, para serem ajustados com o uso. Quando houver outras atividades (histórias, diário), o aviso "sem cartões" pode sugeri-las.

## 5. Dados

| Campo | Tipo | Obrigatório | Validação | Origem |
|---|---|---|---|---|
| Lembretes ligados | sim/não | sim | começa desligado; liga com a primeira permissão concedida ou nas configurações | usuário |
| Horário do lembrete | hora | sim | 6h a 21h, de 30 em 30 minutos; padrão 19h | usuário |
| Data da ativação | data e hora | não | — | sistema |
| Ofertas feitas | quantidade e data da última | sim | 0 a 2 | sistema |
| Aparelho registrado | dados de entrega do navegador | não | só da própria conta; nunca aparece em log | navegador |
| Avisos enviados | tipo, dia e variação | não | um por tipo, dia e conta | sistema |

Excluir a conta apaga tudo isso.

## 6. Estados e Transições

Lembretes da conta:

| Estado | Evento | Próximo |
|---|---|---|
| Nunca ativado | Permissão concedida | Ligado |
| Nunca ativado | Ligar nas configurações | Ligado, mesmo que o aparelho ainda não receba |
| Nunca ativado | "Agora não" ou pedido sem resposta | Nunca ativado; resta no máximo uma oferta |
| Nunca ativado | Permissão negada | Nunca ativado, sem novas ofertas naquele aparelho |
| Ligado | Desligar nas configurações | Desligado |
| Desligado | Ligar nas configurações | Ligado |
| Ligado | Último aparelho perde a permissão ou sai da conta | Ligado, sem aparelhos: nada é enviado |

Decisão no horário do lembrete, com lembretes ligados e sem estudo no dia:

| Situação da conta | Aviso |
|---|---|
| Sem termos, nunca estudou | Primeira palavra, nos dias da RN-004 |
| Sem termos, já estudou antes | Nenhum (o da ofensiva continua valendo) |
| Com termos | Conforme a tabela da RN-007 |

## 7. Edge Cases e Tratamento de Erros

| Cenário | Comportamento |
|---|---|
| Estuda entre o lembrete e as 21h30 | O aviso da ofensiva não sai |
| Estuda com o aviso ainda na tela | O aviso some ao abrir o app |
| App aberto e em foco na hora do aviso | A notificação não aparece naquele aparelho e não é repetida; nos outros aparelhos da conta, aparece |
| Os dois avisos sem leitura | O da ofensiva substitui o anterior |
| Desfaz a única nota do dia | O dia deixa de ser estudado e os avisos voltam a valer |
| Já estuda inglês e abre o curso de coreano | Não recebe "primeira palavra"; o lembrete é o genérico, em coreano |
| Termos ainda sendo preparados pela IA | Lembrete genérico |
| Ativa às 20h, com o horário em 19h | O primeiro lembrete sai no dia seguinte; o da ofensiva ainda pode sair no mesmo dia |
| Muda o horário depois de já ter sido avisado | Nada mais sai hoje no horário novo |
| Permissão removida no Android ou no navegador | O registro inválido é apagado no envio seguinte; as configurações mostram "bloqueado" |
| Registro renovado pelo navegador | O app o atualiza sozinho ao abrir |
| Falha ao registrar o aparelho | "Não foi possível ativar os lembretes. Tente novamente." A oferta continua na tela |
| Serviço de push fora do ar | Nova tentativa dentro da tolerância da RN-014, só se a recusa for certa; depois, descarte e log |
| iPhone com o app aberto no Safari | Sem oferta: o iPhone só permite push com o app na Tela de Início |
| Toque no aviso com alterações não salvas no app | A proteção atual contra perda de dados continua valendo |

## 8. Fora do Escopo

- Notificações no computador. A seção nas configurações aparece lá, só com horário e liga/desliga.
- Lembretes por e-mail, inclusive para quem instala o app e nunca ativa as notificações. Reavaliar com a F-22.
- Aprender o horário habitual de estudo de cada usuário.
- Fuso diferente do de Brasília.
- Avisos de meta quase batida, marcos e recordes.
- Horário ou mensagem por idioma, e horário configurável para a ofensiva.
- Painel de entrega e abertura (ver [I-16](../ideas.md#i-16--monitoramento-de-uso-e-custo)).

## 9. Premissas e Dependências

- **Domínio definitivo:** a permissão vale por endereço. O app já está em `nexo.gbs-software.com.br`.
- **Android:** o Chrome aceita push em sites e apps instalados. A partir do Chrome 155, o pedido de permissão [não bloqueia a tela e pode expirar sem resposta](https://developer.chrome.com/blog/notification-prompts-android); daí a RN-012. A página não diz como isso funciona no app instalado: conferir num aparelho real.
- **Retirada automática:** o Chrome [remove a permissão de sites com pouco uso e muitas notificações](https://blog.google/chromium/automatic-notification-permission/), exceto apps instalados. É mais um motivo para o limite diário e o silêncio após o 7º dia.
- **iPhone:** exige iOS 16.4 ou mais recente, app na Tela de Início e pedido feito a partir de um toque ([WebKit](https://webkit.org/blog/13878/web-push-for-web-apps-on-ios-and-ipados)). O desenho atende a isso, mas a validação será só no Android, que é o que os usuários têm.
- **Entrega não garantida:** economia de bateria e falta de rede podem atrasar ou impedir um aviso.
- **ADR novo:** o envio agendado e o provedor de push são decisões de arquitetura, a registrar no blueprint.
- **Mockups:** aprovados em 2026-12-26 ([registro](../redesign/mockups.md)). A posição da logo e do ícone na notificação varia com o aparelho e a versão do Android: conferir num aparelho real.

## 10. Critérios de Aceite

1. Numa conta sem termos, "Me lembre mais tarde" abre o pedido do sistema, e o convite chega no horário seguinte.
2. O painel aparece no fim da primeira sessão, só depois da comemoração, ou antes se o usuário tocar num botão; "Agora não" não abre o pedido do sistema, e só há mais uma oferta, nas condições da RF-003.
3. Sem estudo no dia, o lembrete chega às 19h com a quantidade de cartões da tela inicial e abre a revisão.
4. Com ofensiva de 2 dias ou mais e sem estudo, o segundo aviso chega às 21h30; com estudo, nenhum chega.
5. Depois do último estudo, os avisos seguem a tabela da RN-007 e param após o 7º dia.
6. Mudar o horário e desligar valem já no próximo envio.
7. Reiniciar o worker no horário do envio não duplica avisos.
8. Sair da conta interrompe os avisos naquele aparelho, e uma conta nunca recebe os de outra.
9. Com o app aberto e em foco no celular na hora do aviso, a notificação não aparece; com o app em segundo plano ou a tela bloqueada, aparece.
10. Validado em produção num Android com o app instalado e fechado.

## 11. Questões em Aberto

Nenhuma.
