# FRD — Enriquecimento por IA (E2)

> Entrega **E2** do [plano de entregas](../delivery-plan.md#e2--enriquecimento-por-ia). Funcionalidades: **F-02** (enriquecimento por IA) e **F-03** (frases de exemplo). Fluxo completo: este FRD é seguido de `feature-blueprint`.
> Depende da E1 ([FRD da captura](../term-capture/frd-term-capture.md)); referências como "RN-006 da E1" apontam para aquele documento.

## 1. Visão Geral

Na E1, os termos ficam guardados com contexto, mas sem explicação. Nesta entrega, cada termo é enriquecido automaticamente por IA, em segundo plano. Ele recebe os sentidos mais comuns com definição em inglês simples e tradução de apoio, as formas flexionadas, a pronúncia (IPA), o registro, as colocações, as confusões comuns, o nível CEFR e de 3 a 5 frases de exemplo. O usuário informa só a palavra e recebe todo o resto. Quando há frase de contexto, a IA também identifica em qual sentido o termo foi encontrado.

A captura nunca espera a IA. Os termos entram numa fila e são processados em segundo plano, respeitando um limite diário de custo. O texto do termo passa a ser o **lema** (`gave up` → `give up`). Quando o lema coincide com um termo existente, o app propõe fundir os dois.

**Conceitos:**

- **Enriquecimento**: o conjunto de informações geradas pela IA para um termo (seção 5.1). Um termo tem no máximo um enriquecimento vigente.
- **Sentido**: um significado do termo (ex.: `run` = correr; `run` = administrar). O enriquecimento lista os sentidos mais comuns e, quando necessário, o sentido em que o usuário o encontrou.
- **Sentido da ocorrência**: o sentido que a frase de contexto de uma ocorrência usa, identificado pela IA.
- **Lema**: a forma base do termo, usada como entrada de dicionário (`gave up` → `give up`, `leaves` em "the leaves are falling" → `leaf`). A forma em que o termo foi visto continua registrada na ocorrência.
- **Processamento**: uma execução do enriquecimento de um termo. Pode ser o primeiro ou um reprocessamento.
- **Limite diário**: teto de custo estimado em US$ das chamadas de IA feitas no dia.

## 2. Atores

| Ator | Papel |
|---|---|
| Usuário autenticado | Único ator. Consulta e edita o enriquecimento, gerencia as frases, pede reprocessamentos, decide fusões e ajusta as configurações de IA. Só enxerga os próprios dados. |
| Sistema (processamento em segundo plano) | Enriquece os termos da fila, aplica retentativas, respeita o limite diário e registra cada chamada de IA. |
| Provedor de IA | Serviço externo que gera o enriquecimento. Pode estar indisponível ou responder de forma inválida. |

## 3. Requisitos Funcionais

### Enriquecimento

**RF-001 — Enfileirar termos pendentes.** Todo termo em estado `pending` entra na fila de enriquecimento, inclusive os capturados na E1 antes desta entrega. A captura e a importação em lote continuam respondendo sem esperar a IA (critério da E1: menos de 300 ms).

**RF-002 — Enriquecer termo.** Ao processar um termo, o sistema envia à IA o texto do termo, todas as frases de contexto das suas ocorrências e as configurações do usuário (nível CEFR e interesses, RF-019). O resultado validado (seção 5.1) torna-se o enriquecimento vigente do termo, e o termo vai para `ready`. Em seguida, o sistema aplica:
- o lema ou a correção de grafia (RN-005 a RN-007);
- a substituição das frases da IA (RN-012);
- a marcação do sentido de cada ocorrência (RN-003).

**RF-003 — Reprocessamento automático.** O termo volta à fila, sem ação do usuário, quando (respeitando RN-010 e RN-011):
- recebe uma nova ocorrência, por captura individual ou por importação em lote (RF-002 da E1);
- tem o texto editado pelo usuário (RF-011 da E1);
- sobrevive a uma fusão (RF-010).

**RF-004 — Reprocessamento manual.** No detalhe de um termo `ready`, `failed` ou `unrecognized`, o usuário pode pedir o reprocessamento. Se o termo tiver edições manuais (RF-007), o pedido exige confirmação: "Reprocessar substituirá suas edições em *X*. Continuar?". O pedido é recusado se o limite diário tiver sido atingido (RN-014).

**RF-005 — Reprocessar todos com falha.** Na lista, quando existir ao menos um termo `failed`, o usuário pode reenfileirar todos os termos `failed` de uma vez. A ação é recusada se o limite diário tiver sido atingido (RN-014).

### Detalhe do termo

**RF-006 — Exibir enriquecimento.** O detalhe de um termo `ready` exibe todos os campos da seção 5.1:
- os sentidos, na ordem de frequência;
- a tradução de apoio e as traduções das frases, ocultas até o usuário tocar para revelar;
- em cada ocorrência com frase de contexto, o sentido que ela usa (RN-003).

Enquanto o termo está `pending` ou `enriching`, o detalhe mostra "Processando…" no lugar do enriquecimento. As ocorrências e as notas continuam visíveis e editáveis normalmente.

**RF-007 — Editar enriquecimento.** O usuário pode editar estes campos de um termo `ready`:
- em cada sentido: definição em inglês e tradução de apoio;
- IPA;
- tipo do termo;
- registro.

Os demais campos só mudam por reprocessamento. O termo passa a ser considerado "com edições manuais" até o próximo processamento concluído.

**RF-008 — Gerenciar frases de exemplo.** No detalhe de um termo `ready`, o usuário pode:
- excluir uma frase gerada pela IA;
- adicionar uma frase própria (texto obrigatório; tradução opcional);
- editar ou excluir uma frase própria.

As frases de contexto das ocorrências aparecem junto às frases de exemplo, identificadas como "sua frase de contexto". Elas não são copiadas: continuam sendo editadas na ocorrência.

### Fusão

**RF-009 — Propor fusão.** Quando o lema (ou a grafia corrigida) de um termo colide com outro termo do usuário (RN-006), o termo fica `ready` com o texto original e exibe o aviso "Já existe *give up*. Fundir os dois?", com link para o outro termo. O aviso aparece no detalhe e como selo na lista (RF-014).

**RF-010 — Fundir termos.** Ao confirmar a fusão:
- o termo existente (o que já tinha o texto do lema) sobrevive; o termo que gerou a proposta é absorvido;
- as ocorrências e as frases próprias do termo absorvido passam para o sobrevivente;
- as notas do absorvido são anexadas às do sobrevivente (RN-006 da E1);
- o termo absorvido é excluído;
- o sobrevivente é reprocessado (RF-003). Se ele tiver edições manuais, a confirmação avisa: "*give up* será reprocessado e suas edições nele serão substituídas.".

Texto, origem e data de criação do sobrevivente não mudam. A fusão é tudo ou nada.

**RF-011 — Manter separados.** O usuário pode recusar a fusão. O aviso desaparece, o termo mantém o texto original, e esse texto passa a contar como confirmado pelo usuário (RN-007). Reprocessamentos futuros não voltam a propor a fusão.

### Termo não reconhecido

**RF-012 — Termo não reconhecido.** Se a IA indicar que o texto não é um termo em inglês e não conseguir propor uma correção de grafia (ex.: `asdf`), o termo vai para `unrecognized`, sem enriquecimento. O detalhe exibe "Não reconhecemos *asdf* como um termo em inglês. Corrija o texto ou exclua o termo.". Corrigir o texto (RF-011 da E1) reprocessa o termo automaticamente (RF-003). O termo não é reprocessado sozinho em nenhuma outra situação, exceto ao receber uma nova ocorrência.

### Lista de termos

**RF-013 — Resumo do enriquecimento na lista.** Na lista (RF-007 da E1), cada termo `ready` mostra, ao lado do texto, o tipo do termo e a tradução de apoio do sentido principal.

**RF-014 — Selos de status.** A lista exibe um selo nos termos que pedem atenção:
- **Processando** (`pending` ou `enriching`);
- **Falhou** (`failed`);
- **Não reconhecido** (`unrecognized`);
- **Fusão pendente** (termo `ready` com proposta de fusão aberta).

**RF-015 — Filtro por status.** A lista pode ser filtrada por: Todos (padrão), Prontos, Processando, Falhou, Não reconhecido, Fusão pendente. O filtro combina com a busca e as ordenações da E1.

**RF-016 — Atualização automática.** Enquanto houver termos `pending` ou `enriching` visíveis na lista ou no detalhe aberto, a tela se atualiza sozinha. O usuário não precisa recarregar para ver o resultado.

### Configurações e custo

**RF-017 — Tela de configurações.** Há uma tela de configurações, acessível pela navegação principal, com:
- nível de inglês (CEFR autodeclarado);
- interesses (texto livre);
- limite diário de custo de IA em US$;
- o gasto de hoje e o custo médio por termo (RF-018).

As mudanças valem para os próximos processamentos (RN-015).

**RF-018 — Gasto visível.** A tela de configurações mostra:
- o gasto estimado de hoje em relação ao limite (ex.: "US$ 0,12 de US$ 0,50");
- o custo médio por processamento concluído (`ready` ou `unrecognized`) nos últimos 30 dias, somando também as tentativas que falharam antes de cada conclusão.

**RF-019 — Contexto do usuário no prompt.** Todo processamento usa o nível e os interesses vigentes no momento em que é executado. Eles orientam a linguagem das definições e os temas das frases de exemplo.

**RF-020 — Registro de chamadas.** Cada chamada ao provedor de IA é registrada, inclusive tentativas que falharam e chamadas de correção de validação, com:
- provedor e modelo;
- operação;
- termo processado;
- tokens de entrada e saída;
- latência;
- custo estimado em US$;
- sucesso ou erro.

Cada enriquecimento vigente guarda o provedor, o modelo e a versão do prompt que o geraram.

## 4. Regras de Negócio

**RN-001 — Conteúdo independente de contexto.** O enriquecimento sempre inclui os sentidos mais comuns do termo (até 5, em ordem de frequência de uso) e de 3 a 5 frases de exemplo, haja ou não frase de contexto. A frase de contexto não restringe o enriquecimento; ela indica o sentido encontrado (RN-003).

**RN-002 — Sentido fora dos mais comuns.** Se uma frase de contexto usar um sentido que não está entre os mais comuns, esse sentido é incluído na lista, além dos demais. O limite de 5 sentidos não vale para os sentidos usados nas ocorrências.

**RN-003 — Sentido da ocorrência.** A cada processamento, cada ocorrência com frase de contexto é associada a exatamente um sentido do enriquecimento. Ocorrências sem frase não têm sentido associado. A associação é refeita em todo processamento. Editar ou excluir uma ocorrência não reprocessa o termo; a ocorrência excluída simplesmente deixa de existir.

**RN-004 — Formas flexionadas.** O enriquecimento lista as formas flexionadas relevantes do lema: passado e particípio de verbos, plural de substantivos e comparativo/superlativo de adjetivos, quando aplicável. Uma expressão sem flexão tem a lista vazia.

**RN-005 — Lema e correção de grafia.** Ao concluir um processamento, se o texto normalizado (RN-001 da E1) da forma canônica devolvida pela IA for diferente do texto normalizado atual do termo, o texto passa a ser a forma canônica, a menos que RN-006 ou RN-007 se apliquem. A forma canônica cobre dois casos: o lema (`gave up` → `give up`) e a correção de um erro de digitação (`recieve` → `receive`). A forma em que o termo foi capturado continua em cada ocorrência (`original_text`). Quando a mudança é uma correção de grafia, o detalhe exibe "Corrigido de *recieve*".

**RN-006 — Colisão do lema.** Se a forma canônica normalizar para o texto normalizado de outro termo do usuário, o texto não muda: o termo fica com a proposta de fusão (RF-009). Se o outro termo for excluído antes da decisão, a proposta é descartada, e o lema é aplicado no próximo processamento.

**RN-007 — Texto confirmado pelo usuário.** Se o usuário editou o texto do termo (RF-011 da E1) ou recusou uma fusão (RF-011), o texto passa a ser confirmado. A IA não o troca mais pelo lema, e o lema só aparece como informação no detalhe. A edição de texto de um termo `unrecognized` é a exceção: ela não confirma o texto, porque o objetivo é justamente permitir uma nova análise.

**RN-008 — Validação da resposta.** Toda resposta da IA é validada contra a seção 5.1. Se a resposta for inválida, o sistema faz uma única nova chamada, informando o erro de validação. Se a segunda resposta também for inválida, o termo vai para `failed`.

**RN-009 — Falhas do provedor.** Falhas transitórias (indisponibilidade, tempo esgotado, limite de requisições do provedor) são retentadas com espera crescente, até 3 tentativas no total por processamento. Esgotadas as tentativas, o termo vai para `failed`. Falhas de configuração (credencial inválida, modelo inexistente) levam o termo a `failed` sem retentativa e são registradas como erro.

**RN-010 — Um processamento por vez.** Um termo nunca tem dois processamentos simultâneos. Se um reprocessamento for disparado enquanto o termo está `enriching`, um único novo processamento é executado ao término do atual, independentemente de quantos disparos ocorreram nesse meio tempo. O mesmo vale para disparos repetidos enquanto o termo está `pending`: o termo é processado uma vez.

**RN-011 — Reprocessamento automático com edições manuais.** Se o termo tiver edições manuais (RF-007), os gatilhos automáticos de RF-003 não reprocessam o termo. Ele permanece `ready` com o aviso "Há contexto novo. Reprocessar substituirá suas edições.", e o reprocessamento só acontece pelo pedido manual (RF-004). A exceção é a fusão confirmada (RF-010), cuja confirmação já incluiu o aviso.

**RN-012 — Frases no reprocessamento.** Um processamento concluído substitui todas as frases geradas pela IA do termo, inclusive as que o usuário excluiu, que podem voltar com outro texto. Frases próprias do usuário e frases de contexto das ocorrências nunca são alteradas pelo processamento.

**RN-013 — Ordem da fila.** Os termos são processados na ordem em que entram na fila, sem prioridade por origem. Cada termo é um item da fila, seja ele de captura individual, importação em lote, backlog da E1, reprocessamento ou fusão. Um termo que já está na fila (`pending`) mantém a posição quando recebe novos gatilhos (RN-010).

**RN-014 — Limite diário de custo.**
- **Dia:** começa à meia-noite no horário de Brasília (`America/Sao_Paulo`).
- **Gasto do dia:** soma do custo estimado de todas as chamadas registradas no dia (RF-020), incluindo falhas.
- **Antes de cada chamada:** se o gasto do dia já atingiu o limite, nenhum processamento novo começa e os termos permanecem na fila (`pending`), sem ir para `failed`.
- **Na virada do dia:** o processamento recomeça sozinho.
- **Tolerância:** uma chamada iniciada abaixo do limite pode terminar acima dele; o excesso de uma única chamada é aceito.
- **Pedidos manuais:** com o limite atingido, o reprocessamento manual e o "reprocessar todos com falha" são recusados com mensagem.
- **Limite zero:** pausa todo o enriquecimento.

**RN-015 — Mudança de configuração.** Mudar o nível, os interesses ou o limite não reprocessa termos existentes. Um limite reduzido abaixo do gasto de hoje pausa o processamento até o dia seguinte.

**RN-016 — Custo estimado.** O custo de cada chamada é estimado a partir dos tokens de entrada e saída e do preço por token do modelo usado, mantido na configuração do sistema. Uma chamada sem informação de tokens (ex.: falha antes da resposta) tem custo zero.

**RN-017 — Isolamento por usuário.** Enriquecimentos, frases, propostas de fusão, configurações, registros de chamada e gasto diário pertencem ao usuário autenticado (RN-012 da E1). Uma fusão só envolve termos do mesmo usuário.

## 5. Dados de Entrada

### 5.1 Enriquecimento (resposta da IA, após validação)

O conteúdo segue o rascunho do [overview §11.2](../project-overview.md#112-schema-de-enriquecimento-rascunho), com os ajustes desta entrega: sentidos em lista, sentido por ocorrência, formas flexionadas, sinal de "não reconhecido" e remoção dos campos de imagem e mnemônica.

| Campo | Tipo | Obrigatório | Validações |
|---|---|---|---|
| Reconhecido | booleano | Sim | Se falso e sem forma canônica, o termo vai para `unrecognized` (RF-012), e os demais campos são ignorados |
| Forma canônica | texto | Sim, se reconhecido | Lema ou grafia corrigida; 1 a 200 caracteres; texto normalizado não vazio |
| Correção de grafia | booleano | Sim, se reconhecido | Indica se a forma canônica corrige um erro de digitação (RN-005) |
| Tipo do termo | enum | Sim | `word`, `phrasal_verb`, `idiom`, `collocation`, `slang`, `acronym`, `other` |
| IPA | texto | Sim | Transcrição na variante americana; até 200 caracteres |
| Sentidos | lista | Sim | 1 a 5 sentidos comuns, mais os exigidos por RN-002. Cada sentido tem classe gramatical, definição em inglês simples (até 300 caracteres) e tradução de apoio em pt-BR (até 200 caracteres) |
| Sentido de cada ocorrência | lista | Sim, se houver ocorrência com frase | Uma entrada por ocorrência com frase, apontando para um sentido existente (RN-003) |
| Formas flexionadas | lista de textos | Sim (pode ser vazia) | RN-004 |
| Registro | enum | Sim | `formal`, `neutral`, `informal`, `slang`, `offensive`, `technical` |
| Nível CEFR | enum | Sim | `A1` a `C2` |
| Frequência | enum | Sim | `very_common`, `common`, `uncommon`, `rare` |
| Colocações | lista de textos | Sim (pode ser vazia) | Até 8 |
| Sinônimos / antônimos | listas de textos | Sim (podem ser vazias) | Até 6 cada |
| Confusões comuns | lista | Sim (pode ser vazia) | Até 3; cada uma com o termo confundido e uma explicação em pt-BR (até 300 caracteres). Inclui falsos cognatos com o português |
| Frases de exemplo | lista | Sim | 3 a 5; cada uma com o texto em inglês (até 300 caracteres), contendo o termo ou uma de suas formas, e a tradução em pt-BR. Variam sentidos e estruturas; usam vocabulário de apoio compatível com o nível e, quando possível, temas dos interesses do usuário |

### 5.2 Edição do enriquecimento (RF-007)

| Campo | Validações |
|---|---|
| Definição em inglês (por sentido) | 1 a 300 caracteres |
| Tradução de apoio (por sentido) | 1 a 200 caracteres |
| IPA | Até 200 caracteres; pode ficar vazio |
| Tipo do termo | Um dos valores de 5.1 |
| Registro | Um dos valores de 5.1 |

Não é possível adicionar, remover ou reordenar sentidos.

### 5.3 Frase própria (RF-008)

| Campo | Obrigatório | Validações |
|---|---|---|
| Texto | Sim | 1 a 300 caracteres após remover espaços nas pontas |
| Tradução | Não | Até 300 caracteres |

### 5.4 Configurações (RF-017)

| Campo | Obrigatório | Padrão | Validações |
|---|---|---|---|
| Nível de inglês | Sim | `B1` | `A1` a `C2` |
| Interesses | Não | vazio | Até 500 caracteres |
| Limite diário de custo (US$) | Sim | `0,50` | De `0,00` a `10,00`, com até 2 casas decimais |

## 6. Estados e Transições

O estado do termo passa a ser exibido nesta entrega (selos e filtro). Ele ganha o valor `unrecognized`, além de `pending`, `enriching`, `ready` e `failed`, que já vinham da E1.

```
                 ┌────────────── gatilho (RF-003/RF-004/RF-005) ───────────────┐
                 ▼                                                              │
 captura ──▶ pending ──(fila, dentro do limite)──▶ enriching ──┬─▶ ready ───────┤
                 ▲                                    │         ├─▶ unrecognized ┤
                 │                                    │         └─▶ failed ──────┘
                 └──── limite atingido: permanece ────┘
```

| Estado atual | Evento | Novo estado | Observações |
|---|---|---|---|
| — | Captura / lote com termo inédito | `pending` | RN-004 da E1 |
| (backlog E1) `pending` | Início da E2 | `pending`, na fila | RF-001; ordem de entrada (RN-013) |
| `pending` | Vez na fila, gasto abaixo do limite | `enriching` | RN-014 |
| `pending` | Gasto do dia atingiu o limite | `pending` | Aguarda o dia seguinte |
| `enriching` | Resposta válida, termo reconhecido | `ready` | Aplica RN-005 a RN-007 e RN-012; pode abrir proposta de fusão |
| `enriching` | Resposta válida, não reconhecido e sem correção | `unrecognized` | RF-012; o enriquecimento anterior, se houver, é descartado |
| `enriching` | Resposta inválida após a nova chamada de correção | `failed` | RN-008 |
| `enriching` | Falha transitória após 3 tentativas, ou falha de configuração | `failed` | RN-009 |
| `enriching` | Gatilho de reprocessamento | `enriching` | Novo processamento ao término (RN-010) |
| `ready` | Nova ocorrência, edição de texto ou fusão | `pending` | Se tiver edições manuais, permanece `ready` com aviso (RN-011), exceto na fusão |
| `ready` | Reprocessamento manual confirmado | `pending` | RF-004 |
| `failed` | Reprocessamento manual, "reprocessar todos" ou nova ocorrência | `pending` | |
| `unrecognized` | Edição de texto, reprocessamento manual ou nova ocorrência | `pending` | RF-012 |
| qualquer | Exclusão do termo | — | Um processamento em andamento é descartado sem efeito |

Ao voltar para `pending`, um termo `ready` mantém o enriquecimento anterior visível até o novo processamento terminar. O detalhe exibe "Reprocessando…" junto ao conteúdo atual. Na lista, o selo é **Processando**. Se o reprocessamento terminar em `failed`, o enriquecimento anterior é preservado e exibido com o aviso de falha.

**Proposta de fusão** (sobre um termo `ready`):

| Situação | Evento | Resultado |
|---|---|---|
| Sem proposta | Processamento conclui com colisão de lema (RN-006) | Proposta aberta |
| Proposta aberta | Usuário confirma a fusão | Termo absorvido excluído; sobrevivente vai para `pending` (RF-010) |
| Proposta aberta | Usuário escolhe "manter separados" | Proposta encerrada; texto confirmado (RF-011, RN-007) |
| Proposta aberta | O outro termo é excluído | Proposta descartada (RN-006) |
| Proposta aberta | Termo é reprocessado | A proposta é reavaliada pelo novo resultado |

## 7. Edge Cases e Tratamento de Erros

| Cenário | Comportamento | Mensagem ao usuário |
|---|---|---|
| Reprocessamento manual com o limite atingido | Pedido recusado | "Limite diário de IA atingido (US$ *X*). O enriquecimento volta amanhã ou ao aumentar o limite." |
| Termos pendentes com o limite atingido | Permanecem `pending` | Selo "Processando" e, na lista, o aviso "Limite diário atingido; os termos restantes serão processados amanhã." |
| Provedor indisponível | Retentativas (RN-009) e depois `failed` | "Não foi possível enriquecer este termo. Tente reprocessar." |
| Resposta inválida da IA | Uma nova chamada de correção e depois `failed` (RN-008) | Mesma mensagem de falha |
| Credencial do provedor inválida | `failed` sem retentativa; erro registrado no log | Mesma mensagem de falha |
| Erro de digitação (`recieve`) | Texto corrigido para `receive` (RN-005) | "Corrigido de *recieve*" no detalhe |
| Erro de digitação que colide com termo existente | Proposta de fusão (RN-006) | "Já existe *receive*. Fundir os dois?" |
| Texto sem sentido (`asdf`) | `unrecognized` (RF-012) | "Não reconhecemos *asdf* como um termo em inglês. Corrija o texto ou exclua o termo." |
| Termo ambíguo sem frase de contexto (`leaves`) | A IA escolhe o lema mais provável; os sentidos cobrem os usos comuns; o usuário pode editar o texto | — |
| Nova ocorrência em termo com edições manuais | Não reprocessa (RN-011) | "Há contexto novo. Reprocessar substituirá suas edições." |
| Vários disparos de reprocessamento seguidos (ex.: lote com 50 linhas do mesmo termo) | Um único processamento adicional (RN-010) | — |
| Termo excluído durante o processamento | O resultado é descartado; nada é recriado | — |
| Outro termo envolvido na fusão foi excluído ou alterado em outra aba | Fusão recusada; proposta reavaliada | "Não foi possível fundir: o termo *Y* mudou. Atualize a página." |
| Notas somadas na fusão excederiam 2000 caracteres | Fusão recusada; nada muda | "As notas dos dois termos ultrapassariam 2000 caracteres. Edite as notas antes de fundir." |
| Falha no meio da fusão | Nada muda (tudo ou nada) | "Não foi possível fundir os termos. Tente novamente." |
| Usuário edita o enriquecimento enquanto o termo é reprocessado | O processamento concluído substitui o enriquecimento, incluindo a edição feita durante o processamento | — |
| Edição de campo inválida (ex.: definição vazia) | Edição recusada | "*Campo* aceita de 1 a *N* caracteres." |
| Frase própria vazia ou longa demais | Recusada | "A frase precisa ter de 1 a 300 caracteres." |
| Limite configurado fora da faixa | Recusado | "Informe um valor entre US$ 0,00 e US$ 10,00." |
| Importação inicial grande (ex.: 1000 termos do backlog) | Processada em segundo plano ao longo de um ou mais dias, conforme o limite; capturas novas entram no fim da fila (RN-013) | Selos "Processando" |

## 8. Fora do Escopo

- TTS e áudio do termo e das frases (F-11, E4).
- Imagens e mnemônicas (F-04, Fase 3). Os campos `is_imageable`, `image_prompt` e `mnemonic_pt` do rascunho do overview §11.2 não fazem parte do enriquecimento desta entrega.
- Cartões, revisão e FSRS (E3); cloze e frases geradas sob demanda (E4).
- Modelo do aprendiz e nível estimado automaticamente (E6); o nível é autodeclarado.
- Botão para regenerar só as frases, sem reprocessar o resto.
- Edição de colocações, sinônimos, antônimos, confusões, formas flexionadas, CEFR e frequência; adição, remoção ou reordenação de sentidos.
- Histórico de versões do enriquecimento e restauração de versão anterior.
- Escolha do provedor ou modelo de IA pela interface.
- Variante britânica de IPA (q7).
- Custo acumulado por termo na interface; relatórios de custo além do gasto do dia e do custo médio.
- Fusão manual de dois termos quaisquer (só existe a fusão proposta pelo lema).
- Alertas de custo por e-mail ou notificação.

## 9. Premissas e Dependências

- **Dependências:** captura, lista, detalhe, edição e o modelo `Term`/`Occurrence` da E1; autenticação da E0.
- **Fila de processamento (q4, resolvida neste brainstorm):** implementada no próprio Postgres, sem novo serviço na VPS. Os detalhes vão para um ADR no blueprint.
- **Provedor de IA (q5):** este FRD não depende do provedor. No blueprint, 2 ou 3 provedores/modelos são comparados com cerca de 20 termos reais, em qualidade (sentidos, IPA, frases) e custo. A escolha vira ADR. O provedor precisa suportar saída estruturada e informar o consumo de tokens.
- **Chaves de API** ficam só no backend, como segredos de produção (AGENTS.md). Testes automatizados não chamam o provedor real.
- **Volume:** de algumas centenas a cerca de mil termos no backlog da E1, depois um crescimento de poucos termos por dia. O limite padrão de US$ 0,50/dia deve processar o backlog em poucos dias. A confirmação vem do custo médio medido no blueprint.
- **Qualidade da IA:** IPA, lema e sentidos podem conter erros. A mitigação é a edição manual, o reprocessamento e a frase de contexto (overview §16).

## 10. Critérios de Aceite

1. Os termos da E1 são enriquecidos sem nenhuma ação do usuário, ao longo de um ou mais dias conforme o limite, e a captura continua respondendo em menos de 300 ms.
2. Um termo capturado só com a palavra recebe os sentidos comuns, as formas flexionadas, a IPA, o registro, as colocações, as confusões, o CEFR e de 3 a 5 frases. Com frase de contexto, a ocorrência mostra o sentido em que foi encontrado.
3. Capturar `gave up` resulta no termo `give up`, com a ocorrência mostrando *gave up*. Se `give up` já existir, aparece a proposta de fusão. Fundir junta ocorrências e notas; manter separados não volta a propor a fusão.
4. `asdf` termina como "não reconhecido"; `recieve` vira `receive`, com a indicação de correção.
5. Com o provedor fora do ar, o termo termina como "falhou" após as retentativas e pode ser reprocessado individualmente ou em grupo.
6. Editar os campos permitidos persiste as edições. Reprocessar pede confirmação e as substitui. Uma ocorrência nova num termo editado não reprocessa sozinha.
7. Frases da IA podem ser excluídas e frases próprias adicionadas; reprocessar preserva as frases próprias.
8. Ao atingir o limite diário, o processamento para, os pedidos manuais são recusados com mensagem, e tudo retoma sozinho no dia seguinte.
9. A tela de configurações altera o nível, os interesses e o limite, e mostra o gasto de hoje e o custo médio por termo. Cada chamada fica registrada com tokens, latência e custo.
10. A lista mostra selos e tradução curta, filtra por status e se atualiza sozinha enquanto há termos processando.

## 11. Questões em Aberto

1. **Provedor e modelo de LLM (q5):** decisão no blueprint, por comparação com termos reais (seção 9).
2. **Fonte dos preços por token (RN-016):** tabela mantida manualmente na configuração. A atualização quando o provedor muda preços fica a cargo do usuário; avaliar no blueprint se há forma mais simples de manter.
