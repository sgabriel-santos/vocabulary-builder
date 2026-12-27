# FRD — Revisão com repetição espaçada (E3)

> Entrega **E3** do [plano de entregas](../delivery-plan.md#e3--revisão-com-repetição-espaçada). Funcionalidades: **F-06** (repetição espaçada), **F-07** (classificação por domínio) e **F-08** (exercício de reconhecimento). Fluxo completo: este FRD é seguido de `feature-blueprint`.
> Depende da E1 ([FRD da captura](../term-capture/frd-term-capture.md)) e da E2 ([FRD do enriquecimento](../term-enrichment/frd-term-enrichment.md)); referências como "RF-008 da E2" apontam para esses documentos. Resolve a questão em aberto **q10** do overview (limiares de `mastered` e `leech`).

## 1. Visão Geral

Na E2, cada termo ganhou sentidos, IPA e frases de exemplo, mas nada garante que o usuário volte a eles. Nesta entrega, cada termo pronto vira um **cartão de significado**, revisado numa sessão diária curta no celular. O usuário vê o termo numa frase, tenta lembrar o significado, revela o verso e se autoavalia (Again, Hard, Good, Easy). O algoritmo FSRS decide quando cada cartão volta. Cada termo passa a ter um **estado de domínio** (novo, aprendendo, em revisão, dominado, problemático), visível na lista com barras de força da memória.

A revisão passa a ser a tela inicial do app. As telas são mobile-first, com os componentes atuais e sem polimento visual; a repaginação vem depois da E3.

**Conceitos:**

- **Cartão**: a unidade de revisão. Nesta entrega, cada termo tem no máximo um cartão, de **significado**.
- **Nota**: a autoavaliação do usuário em cada revisão: **Again** (não lembrei), **Hard** (lembrei com esforço), **Good** (lembrei), **Easy** (lembrei na hora).
- **Recuperabilidade**: a probabilidade estimada de o usuário lembrar o termo agora. Cai com o tempo desde a última revisão.
- **Estabilidade** (em dias): o tempo que a recuperabilidade leva para cair a 90%. Mede a força da memória. Acertos aumentam; erros derrubam. Ex.: estabilidade de 10 dias significa ~90% de chance de lembrar daqui a 10 dias.
- **Dificuldade** (1 a 10): o quanto o termo é difícil para o usuário. Again e Hard aumentam; Easy diminui. Com dificuldade alta, a estabilidade cresce mais devagar.
- **Retenção desejada**: a recuperabilidade em que o cartão volta a ser perguntado. Com 0,90, o usuário esquece cerca de 1 em cada 10 revisões; aumentar para 0,95 quase dobra o número de revisões.
- **Passos de aprendizado**: repetições em minutos, dentro da mesma sessão, antes de um cartão passar a intervalos em dias. Cartão novo: 1 min e 10 min. Cartão esquecido (reaprendizado): 10 min.
- **Fase do cartão** (definida pelo FSRS): **aprendizado** (passos iniciais), **revisão** (intervalos em dias) ou **reaprendizado** (passos após um esquecimento).
- **Lapso**: nota Again num cartão na fase de revisão, isto é, esquecer um termo já aprendido. Errar durante o aprendizado inicial não é lapso.
- **Fuzz**: pequena variação aleatória no intervalo, para que cartões aprendidos juntos não vençam todos no mesmo dia.
- **Dia**: começa à meia-noite no horário de Brasília (`America/Sao_Paulo`), como o limite de custo da E2 (RN-014 da E2).
- **Sessão**: a sequência de cartões apresentada ao usuário num dia, montada pelas regras da seção 4.

> **F-26:** o "dia de Brasília" deste documento passou a ser o dia no fuso da conta ([FRD](../local-time/frd-local-time.md)).

## 2. Atores

| Ator | Papel |
|---|---|
| Usuário autenticado | Único ator. Revisa cartões, se autoavalia, desfaz a última nota, suspende e reativa cartões, consulta o estado de domínio e ajusta as configurações de revisão. Só enxerga os próprios dados. |
| Sistema | Cria os cartões, monta a sessão, agenda as revisões com o FSRS, classifica o domínio e registra o histórico de revisões. É a única fonte do agendamento: a interface nunca calcula intervalos. |
| Sistema (processamento em segundo plano da E2) | Passa a ligar cada frase de exemplo da IA a um sentido (RF-018) e executa o reprocessamento único do backlog (RF-019). |

## 3. Requisitos Funcionais

### Cartões

**RF-001 — Criar cartão.** Quando um termo fica `ready` pela primeira vez, o sistema cria o cartão de significado dele, no estado de domínio `new`. Termos que nunca chegaram a `ready` (só `pending`, `enriching`, `failed` ou `unrecognized`) não têm cartão.

**RF-002 — Cartões do backlog.** Na entrada da E3 em produção, todo termo `ready` existente ganha um cartão `new`. A entrada desses cartões nas sessões é controlada pelo limite de novos por dia (RN-007) e pela ordem dos novos (RN-008).

**RF-003 — Suspender e reativar.** O usuário pode suspender o cartão de um termo:
- durante a revisão, por um menu discreto no cartão (para evitar toques acidentais), o que tira o cartão da sessão em andamento;
- no detalhe do termo.

O cartão suspenso fica fora das sessões, com o progresso congelado. **Reativar**, no detalhe do termo, devolve o cartão às sessões de onde parou; se a data de revisão já passou, ele aparece como vencido.

### Sessão de revisão

**RF-004 — Tela "Revisar".** A tela "Revisar" é a tela inicial do app em qualquer dispositivo e um item da navegação principal, com o número de cartões do dia (ex.: "Revisar · 23"). Ela mostra:
- **com cartões para hoje**: as revisões e os novos do dia (ex.: "23 para hoje · 8 novos"), os vencidos além do limite, se houver ("+12 além do limite"), e o botão "Começar";
- **sem cartões para hoje**: "Tudo em dia. Amanhã: ~*N* cartões." (RF-012).

A lista de termos e a captura continuam a um toque, pela navegação.

**RF-005 — Apresentar a frente.** A frente do cartão mostra o termo em destaque e uma frase (RN-001), com a forma do termo usada nela marcada. A frente não mostra IPA, definição nem tradução. Abaixo do cartão, um texto de ajuda curto lembra o critério de cada nota (RN-016).

**RF-006 — Revelar o verso.** Um toque na frente (ou a tecla espaço no desktop) revela o verso, sem espera: o conteúdo do verso chega junto com o cartão. O verso mostra, de cima para baixo:
1. o **sentido da frase** (definição em inglês e tradução de apoio), em destaque (RN-002);
2. a IPA do termo;
3. a tradução da frase, de exemplo da IA ou de contexto (esta desde 2026-12-25, quando já traduzida; [FRD](../context-translation/frd-context-translation.md)); desde 2026-12-23, no cartão da frente, logo abaixo da frase;
4. "Outros sentidos de *termo*", abertos: definição, tradução e, quando houver, uma frase de exemplo da IA ligada a cada sentido;
5. o aviso de termo problemático, quando o cartão for `leech` (RF-015);
6. um link para o detalhe do termo.

**RF-007 — Dar a nota.** Com o verso revelado, quatro botões fixos na parte de baixo da tela, ao alcance do polegar, registram a nota: Again, Hard, Good e Easy. Cada botão mostra o intervalo que o cartão receberá com aquela nota (ex.: `Again · 10 min`, `Hard · 2 d`, `Good · 4 d`, `Easy · 9 d`), calculado pelo sistema (formato na RN-017). No desktop, as teclas 1 a 4 equivalem aos botões. Não há gestos de arrastar.

**RF-008 — Registrar a revisão.** Cada nota é gravada imediatamente: o sistema atualiza o agendamento do cartão (RN-004), o contador de lapsos (RN-012) e o histórico de revisões (seção 5.3). Em seguida, o próximo cartão aparece, sem tela de carregamento. Se o usuário fechar o app no meio da sessão, nada se perde, e voltar à tela "Revisar" continua de onde parou.

**RF-009 — Desfazer a última nota.** Depois de cada nota, a ação "Desfazer" fica disponível enquanto a tela da sessão estiver aberta. Ela vale só para a **última** nota dada. Desfazer:
- devolve o cartão exatamente ao estado anterior à nota (agendamento, lapsos e domínio);
- apaga o registro daquela revisão do histórico;
- desconta a revisão dos contadores do dia (RN-007);
- mostra o mesmo cartão de novo, pela frente.

Recarregar a página ou sair da sessão encerra a possibilidade de desfazer.

**RF-010 — Encerrar a sessão.** Quando não há mais cartões disponíveis (RN-005 a RN-009), a sessão mostra o resumo "Sessão concluída":
- revisões e novos feitos hoje;
- a previsão de amanhã (RF-012);
- se ainda houver revisões vencidas acima do limite do dia, o botão "Continuar revisando (*N* restantes)" (RF-011).

**RF-011 — Continuar revisando.** "Continuar revisando" apresenta as revisões vencidas restantes, ignorando o limite de revisões do dia. Não traz cartões novos além do limite de novos.

**RF-012 — Previsão de amanhã.** O resumo da sessão e a tela "Revisar" sem cartões mostram a previsão para o dia seguinte: "Amanhã: ~*N* revisões + até *M* novos". *N* é o número de cartões que estarão vencidos amanhã (vencidos até amanhã e ainda não revisados), considerando o estado atual. *M* é o limite de novos por dia, ou menos se houver menos cartões novos disponíveis.

### Domínio (F-07)

**RF-013 — Estado de domínio na lista.** Na lista de termos, cada termo com cartão mostra o **rótulo** do estado de domínio e as **barras de força** (RN-014):

| Estado | Rótulo |
|---|---|
| `new` | Novo |
| `learning` | Aprendendo |
| `review` | Em revisão |
| `mastered` | Dominado |
| `leech` | Problemático |
| cartão suspenso | Suspenso |

O rótulo e as barras convivem com os selos de atenção da E2 (Processando, Falhou, Não reconhecido, Fusão pendente; RF-014 da E2), que não mudam. Um termo pode estar "Em revisão" e "Processando" ao mesmo tempo, durante um reprocessamento. Termos sem cartão não mostram rótulo nem barras.

**RF-014 — Filtro por domínio.** A lista ganha o filtro "Domínio": Todos (padrão), Novo, Aprendendo, Em revisão, Dominado, Problemático, Suspenso e Sem cartão. Ele combina com o filtro de status da E2 (RF-015 da E2), a busca e as ordenações da E1. Um cartão suspenso aparece só em "Suspenso", não no estado de domínio que teria.

**RF-015 — Aviso de termo problemático.** No verso de um cartão `leech`, aparece o aviso "Você esqueceu este termo *N* vezes. Que tal rever a definição, adicionar contexto ou suspender?", com link para o detalhe do termo e o botão Suspender. O cartão continua nas sessões normalmente; ele nunca é suspenso automaticamente.

**RF-016 — Bloco "Revisão" no detalhe do termo.** O detalhe de um termo com cartão mostra:
- o rótulo e as barras de força;
- a próxima revisão (ex.: "em 4 dias", "hoje", "atrasado há 3 dias"), ou "Suspenso";
- o número de lapsos;
- a ação Suspender ou Reativar (RF-003).

### Configurações

**RF-017 — Configurações de revisão.** A tela de configurações (RF-017 da E2) ganha a seção "Revisão", com os campos da seção 5.4. As mudanças valem conforme a RN-015.

### Enriquecimento (mudança na E2)

**RF-018 — Frase de exemplo ligada ao sentido.** Todo processamento de enriquecimento passa a indicar, para cada frase de exemplo gerada pela IA, qual sentido do termo ela usa (seção 5.1). A indicação é validada como os demais campos: um sentido inexistente torna a resposta inválida e segue a RN-008 da E2 (nova chamada de correção). Frases próprias do usuário (RF-008 da E2) não têm sentido associado.

**RF-019 — Reprocessamento único do backlog.** Após a entrada da RF-018 em produção, os termos `ready` **sem edições manuais** (RF-007 da E2) cujo enriquecimento ainda não liga as frases aos sentidos são reprocessados uma vez, automaticamente. Eles entram no fim da fila e seguem todas as regras da E2: ordem da fila, limite diário de custo, lema, fusão e substituição das frases da IA (RN-005 a RN-014 da E2). Durante o reprocessamento, os cartões continuam revisáveis com o enriquecimento anterior. Termos com edições manuais não são reprocessados: o usuário decide quando reprocessá-los (RF-004 da E2).

### Higiene no celular

**RF-020 — Cabeçalho em 360 px.** O nome do app não aparece cortado no cabeçalho em telas de 360 px de largura.

## 4. Regras de Negócio

### Conteúdo do cartão

**RN-001 — Frase da frente (rodízio).** A cada revisão do cartão, a frente usa a próxima frase de um rodízio:
- se o termo tem ocorrências com frase de contexto, o rodízio passa por essas frases, na ordem de captura das ocorrências;
- se não tem nenhuma, o rodízio passa pelas frases de exemplo geradas pela IA, na ordem delas;
- se não tem nenhuma das duas, a frente mostra só o termo.

O rodízio avança a cada nota registrada (desfazer volta a posição) e recomeça do início ao terminar. Frases adicionadas ou excluídas entram ou saem do rodízio a partir da próxima revisão. A marcação da forma do termo na frase (RF-005) usa a forma original da ocorrência ou, para frases da IA, o termo ou uma de suas formas flexionadas; se nenhuma for encontrada na frase, a frase aparece sem marcação.

**RN-002 — Sentido em destaque no verso.** O verso destaca o sentido associado à frase da frente: o sentido da ocorrência (RN-003 da E2) ou o sentido da frase de exemplo (RF-018). Quando a frase não tem sentido associado (frase da IA de um termo ainda não reprocessado, ocorrência capturada depois do último processamento) ou a frente mostra só o termo, o verso mostra todos os sentidos abertos, na ordem de frequência, sem destaque. No caso da frase da IA sem sentido, aparece também a dica "Reprocesse o termo para ligar as frases aos sentidos.".

**RN-003 — Conteúdo atual.** O cartão sempre exibe o conteúdo vigente do termo (texto, enriquecimento, ocorrências, frases). Editar uma definição, reprocessar ou editar uma ocorrência muda o cartão a partir da próxima vez que ele for exibido. O cartão não guarda cópia do conteúdo.

### Agendamento

**RN-004 — FSRS.** O agendamento segue o algoritmo FSRS, com:
- a retenção desejada das configurações (seção 5.4);
- passos de aprendizado de 1 min e 10 min, e passo de reaprendizado de 10 min;
- fuzz ligado;
- os parâmetros padrão do algoritmo (sem otimização pelo histórico nesta entrega).

Os efeitos típicos de cada nota:
- num cartão novo ou em aprendizado: Again volta ao primeiro passo; Good avança um passo e, depois do último, passa a intervalos em dias; Easy passa direto a intervalos em dias;
- num cartão em revisão: Again é um lapso (RN-012), e o cartão vai para reaprendizado; Hard, Good e Easy dão intervalos crescentes nessa ordem.

### Montagem da sessão

**RN-005 — Cartão disponível.** Um cartão está disponível na sessão quando o termo tem cartão não suspenso, está em `ready` ou reprocessando com enriquecimento anterior (`pending`, `enriching` ou `failed` com enriquecimento vigente), e:
- **cartão com intervalo em dias**: a data de vencimento (no horário de Brasília) é hoje ou anterior. O cartão fica disponível desde a meia-noite do dia em que vence, não a partir do horário exato;
- **cartão em passo de minutos** (aprendizado ou reaprendizado): o horário de vencimento já passou, ou está a até 20 minutos no futuro e não há nenhum outro cartão disponível (antecipação);
- **cartão novo**: se ainda cabe no limite de novos do dia (RN-007).

Termos `unrecognized` não aparecem nas sessões; o cartão deles mantém o progresso e volta quando o termo fica `ready`.

**RN-006 — Ordem da sessão.** Os cartões são apresentados nesta prioridade:
1. cartões em passo de minutos já vencidos, do vencimento mais antigo para o mais recente;
2. revisões vencidas (intervalo em dias), das mais atrasadas para as menos atrasadas, em atraso relativo ao intervalo (um cartão de 2 dias atrasado 2 dias vem antes de um de 30 dias atrasado 3 dias);
3. cartões novos, **intercalados** de forma uniforme entre as revisões, e não num bloco no fim, para que os passos de 10 minutos vençam durante a sessão;
4. cartões em passo de minutos antecipados (RN-005), quando não houver mais nada.

**RN-007 — Limites diários.**
- **Novos por dia:** conta os cartões novos que receberam a primeira nota no dia.
- **Revisões por dia:** conta os cartões distintos que já tinham saído do estado `new` e receberam nota no dia. As repetições de passos de minutos de um cartão já contado no dia não contam de novo, e a primeira nota de um cartão novo conta só no limite de novos.
- Desfazer (RF-009) desconta a revisão do contador.
- Revisões feitas por "Continuar revisando" (RF-011) contam no dia, mesmo acima do limite.

**RN-008 — Ordem dos novos.** Os cartões novos entram nas sessões nesta ordem:
1. cartões de termos que ficaram `ready` pela primeira vez nos últimos 7 dias, do mais recente para o mais antigo;
2. os demais, por frequência do termo (`very_common` → `common` → `uncommon` → `rare`), depois por nível CEFR (A1 → C2), depois do mais antigo para o mais recente.

**RN-009 — Proteção contra avalanche.** Os cartões novos do dia só entram na sessão se as revisões vencidas ainda não feitas couberem no saldo do limite de revisões do dia (limite menos revisões já feitas hoje). Depois de dias sem estudar, a sessão fica só com revisões até o atraso caber no limite.

> **Mudança de 2026-12-22 ([repaginação](../redesign/frd-redesign.md), RN-005):** depois de uma nota em cartão extra ("Continuar revisando"), a sessão normal não oferece mais novos até o dia seguinte, mesmo que as vencidas sejam zeradas. Os novos do dia seguem disponíveis em "Continuar revisando", fora da meta.

**RN-010 — Virada do dia.** Os contadores do dia e o vencimento por data recomeçam à meia-noite de Brasília. Uma sessão que atravessa a meia-noite passa a contar as notas no novo dia, e os cartões que vencem no novo dia ficam disponíveis.

**RN-011 — Concorrência.** Uma nota só é aceita se o cartão não mudou desde que foi apresentado (ex.: revisado em outra aba). Caso contrário, a nota é recusada, e a sessão recarrega com o estado atual.

### Domínio

**RN-012 — Lapsos.** O contador de lapsos do cartão aumenta em 1 a cada nota Again dada a um cartão na fase de revisão (intervalo em dias). Notas Again nas fases de aprendizado ou reaprendizado não contam. O contador nunca diminui, exceto por desfazer (RF-009).

**RN-013 — Estado de domínio.** O estado de domínio é derivado do cartão, sem ser escolhido pelo usuário. A primeira regra que se aplica, nesta ordem, define o estado:

| Ordem | Estado | Regra |
|---|---|---|
| 1 | `new` | O cartão nunca recebeu nota |
| 2 | `mastered` | Estabilidade ≥ limiar de dominado (padrão 60 dias) e o cartão não está em reaprendizado |
| 3 | `leech` | Lapsos ≥ limiar de problemático (padrão 5) |
| 4 | `learning` | Fase de aprendizado ou reaprendizado |
| 5 | `review` | Fase de revisão |

- `mastered` usa a **estabilidade**, e não o intervalo, para que mudar a retenção desejada não altere quais termos estão dominados.
- Um termo `leech` que volta a ter estabilidade acima do limiar passa a `mastered` (o problema foi superado). Se tiver um novo lapso, a estabilidade cai, e ele volta a `leech`.
- Suspender não altera o estado de domínio; a interface só exibe "Suspenso" no lugar dele (RF-013).
- Mudar um limiar reclassifica todos os cartões imediatamente.

**RN-014 — Barras de força.** As barras de força têm 5 posições e são calculadas a partir da estabilidade, em faixas proporcionais ao limiar de dominado *L* (os valores entre parênteses valem para *L* = 60 dias):

| Barras | Estabilidade | Cor |
|---|---|---|
| 0 | cartão `new` | cinza |
| 1 | < *L* / 60 (< 1 dia) | vermelho |
| 2 | de *L* / 60 a *L* × 7/60 (1 a 7 dias) | laranja |
| 3 | de *L* × 7/60 a *L* × 21/60 (7 a 21 dias) | amarelo |
| 4 | de *L* × 21/60 a *L* (21 a 60 dias) | verde-claro |
| 5 | ≥ *L* (= dominado) | verde |

As barras sempre aparecem junto do rótulo de texto (RF-013); a cor nunca é a única informação.

### Configurações e exibição

**RN-015 — Efeito das mudanças de configuração.**
- **Retenção desejada:** vale para os agendamentos feitos a partir da mudança. Cartões já agendados mantêm a data de vencimento.
- **Limites diários:** valem na próxima vez que a sessão for montada (ao abrir ou recarregar a tela "Revisar"). As revisões e novos já feitos hoje continuam contando.
- **Limiares de domínio:** reclassificam todos os cartões imediatamente (RN-013).

**RN-016 — Texto de ajuda das notas.**
- **Again:** "Não lembrei ou lembrei o sentido errado."
- **Hard:** "Lembrei com esforço ou só em parte."
- **Good:** "Lembrei."
- **Easy:** "Lembrei na hora, sem esforço."

**RN-017 — Formato dos intervalos.** Os intervalos nos botões (RF-007) são exibidos como:
- menos de 1 hora: "*N* min";
- menos de 1 dia: "*N* h";
- menos de 31 dias: "*N* d";
- menos de 12 meses: "*N* m";
- a partir de 12 meses: "*N* a", com uma casa decimal quando necessário (ex.: "1,5 a").

**RN-018 — Ciclo de vida do cartão.** O cartão acompanha o termo:

| Evento no termo | Efeito no cartão |
|---|---|
| Fica `ready` pela primeira vez | Cartão criado como `new` (RF-001) |
| Reprocessamento (automático, manual ou RF-019), nova ocorrência, edição de texto, aplicação do lema | Mantém o progresso; o conteúdo exibido passa a ser o novo (RN-003) |
| Reprocessamento termina em `failed` | Mantém o progresso; segue revisável com o enriquecimento anterior |
| Vai para `unrecognized` | Mantém o progresso; fica fora das sessões até o termo voltar a `ready` |
| Fusão (RF-010 da E2) | O cartão do termo sobrevivente permanece; o cartão do termo absorvido é excluído com o histórico dele |
| Exclusão do termo | Cartão e histórico de revisões excluídos junto |

**RN-019 — Isolamento por usuário.** Cartões, histórico de revisões e configurações de revisão pertencem ao usuário autenticado (RN-012 da E1). Cartão de outro usuário é tratado como inexistente.

## 5. Dados de Entrada

### 5.1 Enriquecimento: frase de exemplo (mudança na seção 5.1 da E2)

| Campo | Tipo | Obrigatório | Validações |
|---|---|---|---|
| Sentido da frase de exemplo | inteiro (posição do sentido) | Sim, em cada frase de exemplo | Aponta para um sentido existente na lista de sentidos da mesma resposta (RF-018) |

Os demais campos do enriquecimento não mudam.

### 5.2 Nota (RF-007)

| Campo | Tipo | Obrigatório | Validações | Origem |
|---|---|---|---|---|
| Cartão | identificador | Sim | Cartão do usuário, não suspenso, disponível ou apresentado na sessão | Sessão |
| Nota | enum | Sim | `again`, `hard`, `good`, `easy` | Usuário |
| Duração | milissegundos | Sim | ≥ 0; tempo entre a apresentação da frente e a nota | Interface |
| Versão do cartão | identificador | Sim | Deve corresponder ao estado atual do cartão (RN-011) | Sessão |

### 5.3 Histórico de revisões (registrado pelo sistema)

Cada nota gera um registro imutável (exceto pela exclusão via desfazer, RF-009) com:
- cartão;
- nota;
- origem da nota: `user` (nesta entrega, sempre; notas automáticas vêm na E4);
- tipo de exercício: `recognition` (nesta entrega, sempre);
- frase apresentada na frente (ocorrência, frase de exemplo ou nenhuma);
- duração;
- data e hora da revisão (UTC);
- estado completo do agendamento antes e depois da nota (fase, estabilidade, dificuldade, vencimento, passo, lapsos).

O histórico permite desfazer, auditar o agendamento e, no futuro, otimizar os parâmetros do FSRS.

### 5.4 Configurações de revisão (RF-017)

| Campo | Obrigatório | Padrão | Validações | Mensagem de erro |
|---|---|---|---|---|
| Retenção desejada | Sim | `0,90` | De `0,80` a `0,97`, com até 2 casas decimais | "Informe uma retenção entre 0,80 e 0,97." |
| Novos por dia | Sim | `10` | Inteiro de `0` a `50` | "Informe de 0 a 50 novos por dia." |
| Revisões por dia | Sim | `100` | Inteiro de `10` a `500` | "Informe de 10 a 500 revisões por dia." |
| Limiar de dominado (dias de estabilidade) | Sim | `60` | Inteiro de `14` a `365` | "Informe de 14 a 365 dias." |
| Limiar de problemático (lapsos) | Sim | `5` | Inteiro de `2` a `20` | "Informe de 2 a 20 lapsos." |

Cada campo mostra uma explicação curta em pt-BR (ex.: retenção: "Chance de lembrar quando o cartão volta. Mais alta = mais revisões por dia.").

## 6. Estados e Transições

### 6.1 Fase do cartão (FSRS) e estado de domínio

```
            Again ──┐
                    ▼
 criado ──▶ new ──(1ª nota)──▶ aprendizado ──(Good no último passo / Easy)──▶ revisão ◀──┐
                                  ▲   │                                         │        │
                                  └───┘ Again/Hard/Good (passos)               Again     │
                                                                          (lapso +1)     │
                                                                                 ▼       │
                                                                          reaprendizado ─┘
                                                                         (Good/Easy no passo)
```

| Fase atual | Nota | Nova fase | Lapsos | Observações |
|---|---|---|---|---|
| `new` (nunca revisado) | Again, Hard ou Good | aprendizado | — | Volta em 1 ou 10 min, conforme o passo |
| `new` | Easy | revisão | — | Intervalo em dias |
| aprendizado | Again | aprendizado | — | Volta ao primeiro passo (1 min) |
| aprendizado | Good no último passo, ou Easy | revisão | — | Passa a intervalos em dias |
| revisão | Again | reaprendizado | +1 | Volta em 10 min; estabilidade cai |
| revisão | Hard, Good ou Easy | revisão | — | Intervalo cresce |
| reaprendizado | Again | reaprendizado | — | Volta em 10 min |
| reaprendizado | Good ou Easy | revisão | — | Intervalo em dias, menor que o anterior ao lapso |
| qualquer | Desfazer | fase anterior | valor anterior | RF-009 |

Os intervalos exatos são calculados pelo FSRS (RN-004); a tabela mostra as transições típicas. O estado de domínio é recalculado após cada nota (RN-013).

### 6.2 Suspensão

| Situação | Ação | Resultado |
|---|---|---|
| Ativo | Suspender (no cartão ou no detalhe) | Fora das sessões; progresso congelado; exibido como "Suspenso" |
| Suspenso | Reativar (no detalhe) | Volta às sessões; se já venceu, aparece como vencido |

### 6.3 Disponibilidade do cartão conforme o status do termo

| Status do termo | Cartão nas sessões? |
|---|---|
| `ready` | Sim |
| `pending` / `enriching` com enriquecimento anterior | Sim, com o conteúdo anterior |
| `failed` com enriquecimento anterior | Sim, com o conteúdo anterior |
| `unrecognized` | Não (progresso preservado) |

## 7. Edge Cases e Tratamento de Erros

| Cenário | Comportamento | Mensagem ao usuário |
|---|---|---|
| Nenhum cartão disponível hoje | Tela "Revisar" sem cartões | "Tudo em dia. Amanhã: ~*N* cartões." |
| Nenhum termo com cartão (ex.: tudo ainda processando) | Tela "Revisar" vazia, com atalho para a captura | "Nenhum cartão ainda. Os termos viram cartões quando o enriquecimento termina." |
| Só restam cartões em passo de minutos vencendo em até 20 min | Antecipados (RN-005) | — |
| Revisões vencidas acima do limite | Novos do dia não entram (RN-009); resumo oferece "Continuar revisando" | "Continuar revisando (*N* restantes)" |
| Limite de novos = 0 | Só revisões | — |
| Cartão revisado em outra aba enquanto aparece nesta | Nota recusada; sessão recarrega (RN-011) | "Este cartão já foi revisado em outra tela. Atualizando…" |
| Termo excluído durante a sessão | Nota recusada; cartão some da sessão | "Este termo foi excluído." |
| Termo vira `unrecognized` durante a sessão | Cartão sai da sessão na próxima montagem | — |
| Falha de rede ao gravar a nota | Nota não registrada; o cartão continua na tela com o verso aberto, para tentar de novo | "Não foi possível salvar a nota. Tente novamente." |
| Desfazer após recarregar a página | Indisponível (RF-009) | — |
| Sessão atravessa a meia-noite | Notas passam a contar no novo dia; vencidos do novo dia entram (RN-010) | — |
| Frase da frente sem a forma do termo reconhecível | Frase sem marcação (RN-001) | — |
| Termo sem ocorrência com frase e sem frases da IA | Frente só com o termo; verso com todos os sentidos (RN-001, RN-002) | — |
| Ocorrência capturada depois do último processamento (termo com edições manuais) | Entra no rodízio sem sentido associado; verso sem destaque (RN-002) | — |
| Termo com edições manuais e frases da IA sem sentido | Verso sem destaque, com dica (RN-002) | "Reprocesse o termo para ligar as frases aos sentidos." |
| Reprocessamento do backlog (RF-019) traz de volta frases da IA excluídas pelo usuário | Comportamento da RN-012 da E2: frases da IA são substituídas | — |
| Reprocessamento do backlog com limite diário atingido | Continua no dia seguinte (RN-014 da E2); cartões seguem revisáveis | — |
| Fusão com os dois termos tendo cartão | Fica o cartão do sobrevivente (RN-018) | Confirmação da fusão inclui: "O progresso de revisão de *X* será descartado." |
| Configuração fora da faixa | Recusada | Mensagens da seção 5.4 |
| Limiar de dominado alterado | Reclassifica todos os cartões; barras se ajustam (RN-013, RN-014) | — |

## 8. Fora do Escopo

- Exercícios de escuta, lacuna (cloze) e produção escrita (F-08 níveis 2–4; cloze na E4); notas automáticas.
- Áudio e TTS (F-11, E4); cartão de pronúncia (F-09, Fase 2); cartões de correção do diário (F-18).
- Painel e estatísticas de revisão (F-12).
- Otimização dos parâmetros do FSRS com o histórico do usuário (o histórico já fica guardado para isso).
- Meta de duração da sessão (F-06): os limites diários fazem esse papel nesta entrega.
- Adiantar um termo específico, estudar mais novos além do limite, desfazer além da última nota, resetar o progresso de um cartão, editar o agendamento à mão.
- Cartão por sentido ([I-03](../ideas.md#i-03--cartão-por-sentido)); frases completas como termo ([I-02](../ideas.md#i-02--frases-completas-capturadas-como-termo)).
- Revisão offline (q12); lembretes e notificações; gestos de arrastar.
- Polimento visual e identidade (repaginação, depois da E3); tela inicial diferente por dispositivo.
- Ações de reforço por IA para termos problemáticos (nova explicação, mnemônica, imagem; F-04 e F-07 futuros).

## 9. Premissas e Dependências

- **Dependências:** termos, ocorrências, lista, detalhe e edição da E1; enriquecimento, frases, fila, worker, limite de custo e tela de configurações da E2; autenticação da E0.
- **Biblioteca FSRS:** implementação oficial em Python (`fsrs`, 6.3.x em 2026-12), isolada atrás do port `Scheduler` (overview §10.2). A biblioteca trabalha só em UTC, não conta lapsos (o app conta, RN-012) e não oferece prévia de intervalos; a prévia por nota (RF-007) é calculada pelo sistema simulando cada nota. Versão exata e detalhes no blueprint.
- **Relógio injetável:** toda regra dependente de tempo (vencimento por data, passos, antecipação, virada do dia, contadores) usa o port `Clock`, com testes determinísticos.
- **Volume:** ~400 termos `ready` no início, crescendo poucos termos por dia. Com 10 novos por dia, o backlog entra em ~40 dias.
- **Duração da sessão:** estimativa de ~8 s por cartão de reconhecimento. Com 10 novos por dia, o regime fica em ~60–80 revisões por dia, ~10 minutos. A estimativa é validada com o uso real.
- **Custo do reprocessamento do backlog (RF-019):** ~400 termos × ~US$ 0,0016 ≈ US$ 0,65, cerca de 2 dias com o limite padrão de US$ 0,50.
- **Online:** a revisão exige conexão (offline fora do escopo, q12).
- **Classificações de aplicação:** `mastered` e `leech` não são estados do FSRS; são derivados pelo app (overview §10.3).

## 10. Critérios de Aceite

1. Todo termo `ready` tem um cartão; termos novos ganham cartão ao terminar o enriquecimento; o backlog entra a 10 novos por dia, primeiro os recentes, depois por frequência.
2. A frente mostra o termo e uma frase com a forma marcada, alternando entre as frases de contexto do usuário (ou as da IA, se não houver); o verso destaca o sentido daquela frase e mostra a IPA e os outros sentidos.
3. Cada botão mostra o próximo intervalo; a nota é registrada e o próximo cartão aparece sem espera; desfazer devolve o cartão ao estado anterior.
4. Um cartão novo marcado Good volta em 10 min na mesma sessão; um cartão em revisão marcado Again conta um lapso e volta em 10 min.
5. A sessão traz primeiro os vencidos, intercala os novos, respeita os limites, não traz novos quando o atraso excede o limite e oferece "Continuar revisando".
6. **Sem esperas perceptíveis:** numa sessão de ~10 minutos no celular, revelar o verso é instantâneo, o próximo cartão aparece sem carregamento e a gravação da nota responde em menos de 300 ms no servidor.
7. **Cartões certos no dia seguinte:** a previsão "Amanhã: ~*N*" do fim da sessão bate com a tela "Revisar" do dia seguinte, com diferença só pelo que mudou depois (capturas, reativações, novos enriquecimentos). Validado em produção por 3 dias seguidos de uso real, conferindo também a latência das notas nos logs.
8. A lista mostra rótulo e barras de força, filtra por domínio combinado com o filtro de status; o detalhe mostra o bloco "Revisão" com Suspender/Reativar; o cartão suspenso some das sessões.
9. Um termo com 5 lapsos aparece como Problemático, com o aviso no verso; com estabilidade acima de 60 dias, aparece como Dominado.
10. As configurações de revisão alteram retenção, limites e limiares, com os efeitos da RN-015.
11. As frases de exemplo da IA ficam ligadas a um sentido; o backlog sem edições manuais é reprocessado uma vez dentro do limite de custo.
12. "Revisar" é a tela inicial; o nome do app aparece inteiro no cabeçalho em 360 px.

## 11. Questões em Aberto

1. **Frases próprias do usuário no cartão:** as frases de exemplo escritas pelo usuário (RF-008 da E2) não entram no rodízio da frente (RN-001), que usa as frases de contexto das ocorrências e, na falta delas, as da IA. Por isso, o aviso de termo problemático sugere "adicionar contexto" (capturar o termo de novo com uma frase), e não "adicionar uma frase própria". Confirmar se as frases próprias devem entrar no rodízio (sem sentido associado).
