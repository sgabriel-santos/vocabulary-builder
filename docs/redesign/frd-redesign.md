# FRD — Repaginação do app (Nexo) e progresso inicial

> Funcionalidades: repaginação de todas as telas e a parte inicial da **F-12** (ofensiva, meta do dia, contagens e % de acertos), puxada da Fase 3 do [overview](../project-overview.md).
> Parte do [levantamento](audit-current-ui.md), da [identidade](identity.md) e dos [mockups](mockups.md). **O visual está nos mockups; este documento define o comportamento.** Se os dois divergirem, vale este documento.
> Referências como "RN-007 da E3" apontam para os FRDs da [E2](../term-enrichment/frd-term-enrichment.md), da [E3](../spaced-repetition/frd-spaced-repetition.md), da [E5](../sentence-production/frd-sentence-production.md) e da [F-08](../exercise-ladder/frd-exercise-ladder.md).
> **Versão 1.1 (2026-12-22):** decisões tomadas no [blueprint](blueprint-redesign.md): cartões novos depois de "Continuar revisando" ficam fora da meta (RN-005), filtros "Suspensos" e "Fusão pendente" (RF-015) e IBM Plex Sans para o português (§9.3).

## 1. Visão Geral

O app funciona, mas não tem identidade, desperdiça espaço no celular e no desktop e não dá motivo para voltar no dia seguinte. Esta entrega aplica a marca **Nexo** a todas as telas, reorganiza a navegação e a hierarquia, trata os cenários vazios e de erro e mostra o progresso: dias seguidos de estudo, meta do dia e tamanho do vocabulário.

As regras de agendamento, enriquecimento, exercícios e prática não mudam, exceto onde este documento diz o contrário (seção 9.2).

**Conceitos:**

- **Dia**: dia de calendário em Brasília, o mesmo da RN-010 da E3.
- **Dia estudado**: dia em que o usuário deu ao menos uma nota numa revisão ou teve ao menos uma frase avaliada na prática (RN-001).
- **Ofensiva**: quantidade de dias estudados seguidos (RN-002).
- **Recorde**: a maior ofensiva que o usuário já teve.
- **Meta do dia**: os cartões da fila do dia no idioma ativo (RN-005).
- **Modo foco**: tela sem menu nem barra de navegação, usada na revisão.
- **Celular** e **desktop**: os dois layouts dos mockups. A largura em que um vira o outro é decisão do blueprint.

> **F-26:** o "dia de Brasília" deste documento passou a ser o dia no fuso da conta ([FRD](../local-time/frd-local-time.md)).

## 2. Atores

| Ator | Papel |
|---|---|
| Usuário autenticado | Único ator. Estuda, acompanha o próprio progresso e configura o app. Só enxerga os próprios dados. |
| Visitante | Vê apenas o login. |
| Sistema | Registra os dias estudados e calcula ofensiva, meta, contagens e acertos. |

## 3. Requisitos Funcionais

### Identidade e navegação

**RF-001 — Identidade.** Todas as telas usam a paleta, a tipografia e o logo da [identidade](identity.md). O nome **Nexo** aparece no título da página, no login, no menu e no app instalado (nome, ícone e cor do tema).

**RF-002 — Navegação no celular.** Uma barra inferior fixa traz Início, Revisar, "+" (abre a captura), Praticar e Termos, com o item atual destacado. Ela substitui o cabeçalho e o botão flutuante atuais. O idioma ativo e as configurações ficam no topo do Início.

**RF-003 — Navegação no desktop.** Um menu lateral fixo traz "Adicionar termo", Início, Revisar (com o número de cartões restantes, quando houver), Praticar, Termos e Importar. No rodapé ficam o idioma ativo e as configurações. Fora do Início e da tela Ofensiva, o menu mostra também o cartão resumido da ofensiva e da meta, que abre o calendário (RF-009).

**RF-004 — Modo foco.** A sessão de revisão e o resumo dela não mostram menu nem barra. No topo há um botão de fechar, que volta ao Início, e o progresso da sessão. As notas já dadas permanecem gravadas ao fechar.

**RF-005 — Login.** O login segue o mockup de cada layout e ganha um botão para mostrar e esconder a senha. "Esqueci minha senha" e "Cadastrar com o Google" **não aparecem** nesta entrega (I-13).

### Início e progresso

**RF-006 — Início.** Para o idioma ativo, mostra:
- o cartão da ofensiva, com uma faixa de 7 dias (RF-008);
- a meta do dia, com quantos cartões foram feitos e o total (RN-005);
- o botão "Revisar · *N* cartões", com os restantes de hoje;
- o atalho para praticar;
- a contagem de termos por estado (RN-007).

**RF-007 — Meta cumprida.** Sem cartões restantes, a barra fica completa, aparece "Tudo em dia. Amanhã: cerca de *N* cartões", e a ação principal passa a ser praticar. Se houver revisões vencidas além do limite diário, a mensagem é "Limite de hoje atingido", com "Continuar revisando · *N*" (RF-011 da E3).

**RF-008 — Cartão da ofensiva.** O texto depende da situação:

| Situação | Título | Apoio |
|---|---|---|
| Já estudou hoje | "*N* dias de ofensiva" | "Hoje já conta · recorde: *R* dias" |
| Ainda não estudou hoje, mas estudou ontem | "*N* dias de ofensiva" | "Estude hoje para chegar a *N+1*" |
| Não estudou hoje nem ontem | "Recomece hoje" | "Recorde: *R* dias" |
| Nunca estudou | "Comece sua ofensiva" | "Uma revisão ou prática por dia já conta" |
| Hoje superou o recorde anterior | "*N* dias de ofensiva" | "Novo recorde!" |

A faixa tem 7 dias e começa no primeiro dia da ofensiva atual (sem ofensiva, em hoje); a partir do sétimo dia, mostra os 7 dias até hoje. Assim, um círculo vazio depois de hoje é um dia por vir, nunca um dia perdido, que só aparece no calendário (mudança de 2026-12-28; antes era a semana de segunda a domingo). Os dias estudados ficam marcados, o dia de hoje leva o rótulo "Hoje", fica em destaque e, se ainda não foi estudado, tracejado. Com *N* = 1, o texto usa o singular.

**RF-009 — Calendário da ofensiva.** Tocar no cartão abre a tela "Ofensiva", com a ofensiva atual, o recorde, o total de dias estudados e o calendário do mês. Os dias estudados ficam marcados, e os seguidos aparecem ligados por uma faixa. O celular mostra um mês, e o desktop, dois. A navegação vai do mês do primeiro dia estudado até o mês atual. Tocar num dia não faz nada.

**RF-010 — Fim da sessão.** O resumo mostra os cartões feitos hoje, a % de acertos (RN-006), a ofensiva, a previsão de amanhã e, quando houver, "Continuar revisando".

### Revisão

**RF-011 — Resposta e notas na faixa inferior.** No celular, "Mostrar resposta" ocupa a mesma faixa onde depois aparecem os quatro botões de nota. Os nomes Again, Hard, Good e Easy continuam em inglês. A explicação deles sai de baixo do cartão e vai para o menu "⋯".

**RF-012 — Atalhos visíveis.** No desktop, os botões mostram os atalhos que já existem (Espaço, 1 a 4 e Enter).

**RF-013 — Tradução continua escondida.** Durante a revisão, traduções que revelam a resposta só aparecem no verso, como hoje.

### Termos

**RF-014 — Lista de termos.** Mostra termo, tradução principal e barras de força. O desktop usa uma tabela, com a próxima revisão e a data de captura, e um painel lateral com o termo selecionado. Os selos aparecem só em situações especiais: "Na fila", "Preparando…", "Falhou", "Não reconhecido", "Fusão pendente" e "Suspenso".

**RF-015 — Filtros.** Os estados viram botões com contagem: Todos, Novos, Aprendendo, Em revisão, Dominados e Problemáticos. "Em preparo", "Falhou", "Não reconhecido", "Suspensos" e "Fusão pendente" aparecem no fim da fila só quando houver termos nessas situações. As contagens são do idioma ativo e não mudam com a busca. As opções de ordenação atuais continuam.

**RF-016 — Busca pela tradução.** A busca passa a procurar também na tradução principal, além do termo, das notas e das frases de contexto.

**RF-017 — Detalhe do termo.** O significado vem primeiro. A revisão fica numa faixa compacta, e o restante, nas abas Sentidos, Frases, Prática e Origem. Editar, reprocessar, suspender e excluir ficam no menu "⋯". A tradução dos sentidos fica **visível**, sem "Mostrar tradução".

### Captura e importação

**RF-018 — Captura.** No celular, "+" abre a captura com as abas "Um termo" e "Lista". Fonte, minuto e notas ficam em "Mais detalhes", recolhido no celular e aberto no desktop. O link "Escreva em português" **não aparece** nesta entrega (I-11).

**RF-019 — Prévia da importação.** No desktop, a prévia aparece ao lado do texto e se atualiza sozinha cerca de meio segundo depois da última alteração. No celular, continua no botão "Pré-visualizar". A importação só é liberada quando a prévia corresponde ao texto atual.

### Prática e histórico

**RF-020 — Avaliação da prática.** O topo mostra "*X*/*Y* termos bem usados" e a naturalidade, em verde quando metade ou mais dos termos foi bem usada e em amarelo abaixo disso. O link "Histórico" aparece em Praticar também quando não há termo elegível. Os vereditos usam selo com ícone e texto, sem emoji.

**RF-021 — Histórico e detalhe da rodada.** O histórico mostra a naturalidade em selo. O detalhe mostra uma tentativa por vez, em abas, com a mais recente aberta. Excluir a rodada fica no menu "⋯", com a confirmação atual.

### Configurações

**RF-022 — Configurações em blocos.** Os campos atuais são agrupados em: idioma ativo, interesses, áudio, uso de IA, avançado e conta. "Avançado" (retenção, dias para dominado e lapsos para problemático) começa recolhido no celular. "Conta" mostra o e-mail e "Sair".

**RF-023 — Salvar.** Quando algo muda, aparece a barra "Alterações não salvas", com "Descartar" e "Salvar", sempre visível. Sair da tela com alterações pendentes pede confirmação. Um valor inválido mostra a mensagem abaixo do campo, abre o bloco "Avançado" se o campo estiver nele e nada é salvo.

### Cenários alternativos

**RF-024 — Estados vazios.** Toda tela sem conteúdo explica o motivo e oferece a próxima ação, conforme a seção 7.1.

**RF-025 — Carregando.** Listas e detalhes mostram um esqueleto com o formato do conteúdo, no lugar de "Carregando…".

**RF-026 — Erros.** Toda falha ao carregar mostra uma mensagem e "Tentar de novo". Falhas ao enviar nunca apagam o que o usuário digitou.

## 4. Regras de Negócio

**RN-001 — O que marca o dia.** Uma nota gravada em qualquer exercício ou uma frase avaliada com sucesso, em qualquer idioma. Não contam: abrir o app, capturar ou importar termos, sortear termos, gravar áudio ou enviar uma frase cuja avaliação falhou. Vale o momento em que a nota ou a avaliação foi gravada.

**RN-002 — Cálculo da ofensiva.** É a quantidade de dias estudados seguidos que termina hoje ou, se hoje ainda não foi estudado, ontem. Se nem hoje nem ontem foram estudados, é zero. Não há tolerância nem recuperação de dia perdido.

**RN-003 — Por conta.** Ofensiva, recorde, total e calendário são da conta e não mudam ao trocar o idioma ativo. Meta, contagens de termos e % de acertos são do idioma ativo.

**RN-004 — O dia estudado permanece.** Excluir termo, cartão ou rodada não desmarca o dia. A única exceção é **desfazer a nota** (RF-009 da E3): se ela era a única atividade daquele dia, ele deixa de ser estudado. Os dias anteriores a esta entrega são recuperados das revisões e práticas que ainda existem.

**RN-005 — Meta do dia.** O total são os cartões distintos da fila do dia: os que já receberam nota hoje mais os que ainda faltam, respeitando os limites diários. Regras:
- um cartão conta **uma vez**, mesmo que volte em minutos;
- ele só conta como feito quando não volta mais hoje, então `feitos = total − restantes`;
- cartões de "Continuar revisando" não entram nem nos feitos nem no total;
- depois de revisar algum cartão extra, os novos que ainda não tinham entrado na fila do dia só aparecem em "Continuar revisando", também como extras; a sessão normal volta a oferecê-los no dia seguinte;
- o total pode mudar durante o dia, se termos novos ficarem prontos, um cartão for suspenso ou os limites mudarem.

**RN-006 — % de acertos.** Respostas de hoje com nota diferente de Again, divididas por todas as respostas de hoje no idioma ativo, em número inteiro arredondado. Inclui as repetições do mesmo cartão, todos os exercícios e "Continuar revisando". Notas desfeitas não contam. Sem respostas, não aparece.

**RN-007 — Contagem por estado.** Usa os mesmos estados e regras dos filtros da lista de termos, para os números coincidirem. "Problemáticos" só aparece no Início quando houver algum. Termos sem cartão (em preparo, com falha ou não reconhecidos) entram só no total.

**RN-008 — Recorde.** É a maior ofensiva de todo o histórico, inclusive a atual. "Novo recorde!" aparece só no dia em que a ofensiva atual ultrapassa a maior anterior, e apenas se já houve outra ofensiva.

**RN-009 — Acessibilidade.** Texto com contraste mínimo de 4,5:1, alvos de toque de pelo menos 44 px no celular, foco visível no teclado e nenhuma informação dada só pela cor. No calendário, cada dia informa ao leitor de tela a data e se foi estudado.

## 5. Dados

### 5.1 Entrada

Nenhum campo novo é preenchido pelo usuário. Validações de login, captura, importação, prática e configurações continuam as atuais.

### 5.2 Dados novos exibidos

| Dado | Escopo | Regra |
|---|---|---|
| Dias estudados, por mês | conta | RN-001, RN-004 |
| Ofensiva atual, recorde e total de dias | conta | RN-002, RN-008 |
| Hoje já foi estudado | conta | RN-001 |
| Meta do dia: feitos e total | idioma ativo | RN-005 |
| Respostas e acertos de hoje | idioma ativo | RN-006 |
| Termos por estado | idioma ativo | RN-007 |
| Próxima revisão de cada termo na lista | termo | data do agendamento atual |

## 6. Estados e Transições

### 6.1 Ofensiva

| Situação | Evento | Resultado |
|---|---|---|
| Nunca estudou | primeira nota ou frase avaliada | ofensiva 1, recorde 1 |
| Estudou ontem, hoje não | nota ou frase avaliada | ofensiva + 1 |
| Estudou ontem, hoje não | meia-noite | ofensiva 0 |
| Já estudou hoje | mais atividade | sem mudança |
| Já estudou hoje | meia-noite | ofensiva mantida; hoje volta a ficar pendente |
| Já estudou hoje | desfazer a única atividade do dia | volta à situação anterior, inclusive o recorde |
| Ofensiva zerada | nota ou frase avaliada | ofensiva 1; recorde mantido |

### 6.2 Meta do dia

| Situação | Condição | Início mostra |
|---|---|---|
| Sem cartões | nenhum termo virou cartão | estado vazio (7.1) |
| Em andamento | há restantes | progresso e "Revisar · *N* cartões" |
| Em dia | sem restantes e sem excedente | "Tudo em dia" |
| Limite atingido | sem restantes, com excedente | "Limite de hoje atingido" |

Se não havia nenhum cartão para hoje (total zero), aparece "Tudo em dia", sem a barra.

## 7. Edge Cases e Tratamento de Erros

### 7.1 Estados vazios

| Tela | Condição | Mensagem | Ação |
|---|---|---|---|
| Início | nenhum termo no idioma ativo | "Vamos montar seu vocabulário em *idioma*", com três passos | Adicionar primeiro termo · Importar uma lista |
| Início | há termos, mas nenhum cartão pronto | "Preparando seus primeiros cartões" | Ver termos |
| Revisar | nenhum cartão | "Nenhum cartão para revisar ainda" | Adicionar termo · Importar uma lista |
| Revisar | tudo feito | "Tudo em dia!", com a previsão de amanhã | Praticar com frases · Voltar ao início |
| Revisar | limite atingido | "Limite de hoje atingido" | Continuar revisando · Parar por hoje |
| Termos | nenhum termo | "Seu vocabulário começa aqui" | Adicionar termo · Importar uma lista |
| Termos | busca sem resultado | "Nenhum termo com “*busca*”" | Adicionar "*busca*" · Limpar busca |
| Termos | filtro sem resultado | "Nenhum termo neste filtro" | Ver todos |
| Praticar | nenhum termo elegível | "Revise alguns cartões primeiro" | Ir para a revisão |
| Histórico | nenhuma rodada | "Você ainda não praticou" | Praticar agora |

"Adicionar "*busca*"" abre a captura com o termo preenchido, sem salvar.

### 7.2 Erros e avisos

| Cenário | Comportamento | Mensagem |
|---|---|---|
| Falha ao carregar qualquer tela | Mensagem no lugar do conteúdo; navegação continua | "Não foi possível carregar *o conteúdo*. Verifique sua conexão e tente de novo." |
| Falha em parte do Início (ofensiva, contagens ou meta) | O que carregou continua; um aviso só para tudo o que falhou | "Você está sem internet" ou "O Nexo não respondeu" + Tentar de novo ([T-012 da F-27](../reliability/blueprint-reliability.md#44-pr-3--avisos-de-falha)) |
| Login recusado | E-mail continua preenchido | "E-mail ou senha inválidos" |
| Tentativas demais no login | — | "Muitas tentativas. Aguarde um minuto e tente de novo." |
| Termo em preparo | Detalhe mostra a frase de contexto e esqueletos; atualiza sozinho | "Preparando este termo" |
| Termos com falha | Aviso acima da lista | "*N* termos não puderam ser preparados" + Tentar de novo |
| Termo não reconhecido | Detalhe sem enriquecimento | "Não reconhecemos “*termo*” em *idioma*" + Corrigir o texto · Excluir termo |
| Limite diário de IA, com termos na fila | Aviso acima da lista | "Limite de IA de hoje atingido. Os termos na fila serão preparados amanhã." + Ver limite |
| Limite diário de IA, na prática | Frase continua no campo | "Limite de IA de hoje atingido. A prática volta amanhã." |
| Falha na avaliação da prática | Frase continua no campo | "Não foi possível avaliar agora. Sua frase continua aqui." + Tentar de novo |
| Menos termos elegíveis que o pedido | Prática segue com os disponíveis | "Só há *N* termos disponíveis" |
| Microfone bloqueado | Escrita continua disponível | "Permita o uso do microfone" |
| Falha ao gerar áudio | — | "Não foi possível gerar o áudio" + Gerar de novo |
| Lista com mais de 1.000 linhas | Prévia não é pedida; importação bloqueada | "São *N* linhas e o limite é 1.000. Divida a lista em partes." |
| Falha na prévia automática | Texto continua no campo; importação bloqueada | "Não foi possível gerar a prévia." + Tentar de novo |
| Texto muda enquanto a prévia carrega | Só vale a prévia do texto mais recente | — |
| Excluir termo | Pede confirmação | "As frases, os áudios e o progresso dele serão apagados e não dá para desfazer. Sua ofensiva não muda." |

### 7.3 Casos de borda

| Cenário | Comportamento |
|---|---|
| Sessão atravessa a meia-noite | Cada nota conta no dia em que foi gravada (RN-010 da E3) |
| App aberto de um dia para o outro | Ofensiva e meta se atualizam quando o usuário volta ao app ou muda de tela |
| Estudo em dois aparelhos | Os dois mostram o mesmo progresso depois de atualizar; o dia conta uma vez |
| Idioma novo, sem termos, com ofensiva em andamento | Início mostra os três passos e a ofensiva real |
| Dia sem nenhum cartão para revisar | O dia só conta se o usuário praticar ou usar "Continuar revisando"; a tela "Tudo em dia" oferece a prática |
| Usuário viaja para outro fuso | O dia continua sendo o de Brasília |
| Tradução ou termo muito longo | Quebra ou corta com reticências, sem empurrar as ações para fora da tela |

## 8. Fora do Escopo

- Modo escuro, mascote e degradê no ícone.
- Recuperação de senha e cadastro com o Google (I-13), captura em português (I-11) e adicionar termo a partir da frase (I-12).
- Recuperar um dia perdido, congelar a ofensiva, lembretes e notificações.
- Detalhe do que foi feito em cada dia do calendário.
- Restante da F-12: gráficos, acerto por tipo de exercício, previsão de carga e pronúncia.
- Meta diária configurável à parte: os limites por idioma já a definem.
- Uso offline.
- Renomear repositório, pacotes, banco ou domínio.

## 9. Premissas e Dependências

### 9.1 Premissas

- Os mockups usam dados de exemplo; nomes e números não são requisitos.
- Dias cujas únicas revisões eram de termos já excluídos antes desta entrega não podem ser recuperados.
- O app instalado pode demorar a mostrar o nome e o ícone novos, porque isso depende do Android.

### 9.2 Regras anteriores que mudam

| Regra atual | Passa a ser |
|---|---|
| E2: tradução escondida atrás de "Mostrar tradução" no detalhe | visível no detalhe (RF-017) |
| E1: busca só em termo, notas e contexto | inclui a tradução principal (RF-016) |
| E1: prévia da importação só por botão | automática no desktop (RF-019) |
| E3: legenda das notas abaixo de cada cartão | no menu "⋯" (RF-011) |
| E3: resumo da sessão só com quantidades | inclui % de acertos e ofensiva (RF-010) |
| E3 (RN-009): novos liberados na sessão normal quando os vencidos acima do limite são zerados | depois de um cartão extra, novos só em "Continuar revisando" até o dia seguinte (RN-005) |

### 9.3 Dependências

- Fontes da identidade servidas pelo próprio app: IBM Plex Sans para o latim (a versão KR não tem as letras acentuadas do português) e IBM Plex Sans KR para o Hangul.
- O overview e o plano de entregas precisam registrar o nome Nexo e a parte da F-12 antecipada.

## 10. Critérios de Aceite

1. Todas as telas correspondem aos mockups em 360 px e 1280 px, em inglês e coreano, sem rolagem horizontal nem texto cortado.
2. Uma única revisão marca o dia; uma única frase avaliada também; capturar um termo, não.
3. Estudar em coreano mantém a ofensiva ao voltar para o inglês, e a meta muda com o idioma.
4. Um dia sem estudo zera a ofensiva e mantém o recorde.
5. Excluir o único termo revisado num dia mantém o dia marcado; desfazer a única nota do dia o desmarca.
6. Um cartão marcado Again e revisto dez minutos depois conta uma vez na meta e duas respostas na % de acertos.
7. "Continuar revisando" não altera a meta já cumprida.
8. As contagens do Início coincidem com as dos filtros de Termos.
9. Depois do deploy, o calendário já mostra os dias estudados antes desta entrega.
10. Uma conta sem nenhum termo consegue sair do Início e chegar à primeira captura sem encontrar tela em branco.
11. Com a rede desligada, cada tela mostra o erro com "Tentar de novo", e a frase digitada na prática não se perde.
12. O login não mostra "Esqueci minha senha" nem "Cadastrar com o Google".
13. A revisão continua com o próximo cartão sem carregamento perceptível (critério 6 da E3).

## 11. Questões em Aberto

Nenhuma bloqueia o blueprint. A divisão da entrega em PRs (um só ou em fases) será proposta nele.
