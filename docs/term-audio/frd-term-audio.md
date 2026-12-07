# FRD — Áudio dos termos e das frases (E4)

> Entrega **E4** do [plano de entregas](../delivery-plan.md#e4--áudio-dos-termos-e-das-frases), reduzida ao áudio. Funcionalidade: **F-11** (áudio de referência por TTS). Fluxo completo: este FRD é seguido de `feature-blueprint`.
> Depende da E1 ([FRD da captura](../term-capture/frd-term-capture.md)), da E2 ([FRD do enriquecimento](../term-enrichment/frd-term-enrichment.md)) e da E3 ([FRD da revisão](../spaced-repetition/frd-spaced-repetition.md)); referências como "RF-008 da E2" apontam para esses documentos. Resolve a questão em aberto **q7** do overview (sotaque: americano, sem opção de troca).
> **Versão 1.1 (2026-12-07):** ajustes decididos no [blueprint](blueprint-term-audio.md) (§1.2, §1.6): textos com áudio em termos com enriquecimento vigente (RN-001, RF-001 a RF-003); "frase da IA editada" sai da RF-002 (a API não permite editar frases da IA); trava mensal da franquia (RN-004); custo real em vez do preço de tabela (RN-007); acesso ao arquivo pela sessão do dono em vez de endereço que expira (RN-009, critério 9); serviço, armazenamento e backup definidos (§9); questões da §11 resolvidas. Decisões nos ADRs [0017](../adr/0017-tts-google-cloud-chirp3.md) e [0018](../adr/0018-audio-storage-vps-volume.md).
> **Mudança de escopo da E4 (2026-12-06):** a lacuna e a regra de progressão (F-08, q9) saem desta entrega e ficam em espera, para depois do áudio; a exportação JSON (F-14) vai para o fim do MVP. O plano de entregas é atualizado junto com este FRD.

## 1. Visão Geral

O usuário aprende inglês principalmente com vídeos, onde **ouve** as palavras antes de vê-las escritas. Até a E3, o app só mostra o texto e a IPA, então ele não sabe como o termo soa nem como soa dentro de uma frase. Nesta entrega, o termo e cada frase ganham **áudio com voz natural**, gerado automaticamente em segundo plano, guardado e reaproveitado. O usuário ouve com um toque no detalhe do termo e no cartão de revisão, inclusive na frente, e pode ouvir as frases mais devagar.

**Conceitos:**

- **Texto com áudio**: o texto do termo, as frases de exemplo da IA, as frases de contexto das ocorrências e as frases próprias do usuário, em termos com enriquecimento vigente (RN-001).
- **Áudio**: a fala de um texto com áudio, gerada por um serviço de conversão de texto em fala (TTS) com voz neural natural e sotaque americano.
- **Áudio do texto exato**: o áudio pertence ao texto exato que ele fala. Mudar o texto exige um áudio novo; dois lugares com o mesmo texto compartilham o mesmo áudio (RN-002).
- **Fila de áudio**: os textos com áudio que ainda não têm áudio, processados em segundo plano pelo mesmo processamento da E2.
- **Dia** e **limite diário de custo**: os mesmos da E2 (RN-014 da E2).

## 2. Atores

| Ator | Papel |
|---|---|
| Usuário autenticado | Único ator. Ouve os áudios no detalhe do termo e na revisão, ouve frases mais devagar, liga ou desliga a reprodução automática e pede a geração de novo de um áudio que falhou. Só enxerga os próprios dados. |
| Sistema (processamento em segundo plano) | Gera os áudios que faltam, aplica as retentativas, respeita o limite diário e a prioridade do enriquecimento, registra o custo de cada chamada e apaga os áudios que deixaram de ser usados. |
| Serviço de TTS (externo) | Converte texto em fala. Escolhido no blueprint (seção 9). |

## 3. Requisitos Funcionais

### Geração

**RF-001 — Gerar áudios do termo.** Quando um termo ganha enriquecimento (primeiro `ready` ou reprocessamento), o sistema coloca na fila de áudio os textos com áudio dele que ainda não têm áudio: o texto do termo, as frases de exemplo da IA, as frases de contexto das ocorrências e as frases próprias.

**RF-002 — Gerar áudio de texto novo ou alterado.** Num termo com enriquecimento vigente, o texto com áudio que surge ou muda entra na fila de áudio, se ainda não houver áudio para o texto exato (RN-002):
- frase própria adicionada ou editada (RF-008 da E2);
- ocorrência nova com frase de contexto, ou frase de contexto editada (RF-013 da E1);
- texto do termo editado (RF-011 da E1);
- frases e textos que chegam por fusão de termos (RF-010 da E2).

Edições que não mudam o texto (outros campos, a mesma frase salva de novo) não geram áudio. As frases da IA não são editáveis (só excluídas ou trocadas no reprocessamento); por isso "frase da IA editada" saiu da lista na versão 1.1.

**RF-003 — Áudio do backlog.** Na entrada da E4 em produção, todos os textos com áudio dos termos existentes com enriquecimento vigente entram na fila de áudio. Eles são processados aos poucos, dentro do limite diário e da trava mensal (RN-004) e depois do enriquecimento (RN-005).

**RF-004 — Gerar áudio de novo.** No detalhe do termo, um áudio que falhou de vez (RN-006) oferece a ação "Gerar áudio de novo", que devolve o texto à fila de áudio com as tentativas zeradas. A ação é recusada, com mensagem, se o limite diário tiver sido atingido (mesma regra dos pedidos manuais da E2, RN-014 da E2).

### Reprodução

**RF-005 — Botão de áudio.** Cada texto com áudio exibido nas telas da RF-006 e da RF-007 tem um botão de ouvir. O botão aparece **sempre**, em um destes estados:
- **disponível**: um toque toca o áudio; tocar de novo durante a reprodução recomeça do início;
- **gerando**: desativado, com a explicação "Áudio sendo gerado" (inclui a espera pelo limite diário);
- **falhou**: desativado, com a explicação "Não foi possível gerar o áudio".

Só um áudio toca por vez: começar outro interrompe o atual.

**RF-006 — Áudio no detalhe do termo.** O detalhe do termo mostra o botão de ouvir ao lado do termo e de cada frase: frases de contexto das ocorrências, frases de exemplo da IA e frases próprias. Termos que não estão `ready` não mostram botões de áudio.

**RF-007 — Áudio no cartão de revisão.** O cartão mostra, **na frente e no verso**:
- o botão do **termo**, em destaque, ao lado do termo;
- um botão discreto em **cada frase exibida**: a frase da frente (RN-001 da E3) e as frases que o verso mostra (frases da IA ligadas aos outros sentidos, RF-006 da E3).

Os botões não revelam o verso nem interferem nas notas (teclas e botões da RF-007 da E3).

**RF-008 — Ouvir mais devagar.** Cada frase com botão de ouvir tem também um botão discreto de reprodução lenta (ícone de tartaruga), que toca o mesmo áudio a 0,75× da velocidade, sem alterar o tom da voz. Segue os mesmos estados da RF-005. O termo não tem reprodução lenta.

**RF-009 — Sem espera na revisão.** O áudio do cartão atual e o do próximo cartão (termo e frase da frente) chegam ao aparelho antes de serem pedidos, de modo que tocar não tem espera perceptível.

**RF-010 — Reprodução automática.** A tela de configurações ganha a seção "Áudio" com duas opções, **desligadas por padrão**:
- **Tocar o termo automaticamente**;
- **Tocar a frase automaticamente**.

Ligadas, elas tocam o áudio quando a **frente** de um cartão aparece na revisão. Com as duas ligadas, toca o termo e, ao terminar, a frase da frente. A reprodução automática não acontece no detalhe do termo, nem quando o áudio não está disponível (o cartão segue normalmente, sem aviso). Se o navegador bloquear a reprodução automática antes de qualquer toque do usuário na página, o áudio não toca e nada mais muda.

### Limpeza

**RF-011 — Apagar áudios sem uso.** Um áudio que deixou de corresponder a qualquer texto com áudio do usuário é apagado: frase editada ou excluída, frases da IA substituídas por um reprocessamento, ocorrência excluída, termo excluído (RF-012 da E1), termo absorvido por fusão.

## 4. Regras de Negócio

**RN-001 — Textos com áudio.** Têm áudio, apenas em termos com **enriquecimento vigente** (`ready`; em reprocessamento; ou `failed` depois de já ter ficado `ready`, que mantém o enriquecimento): o texto do termo, cada frase de exemplo da IA, cada frase de contexto de ocorrência e cada frase própria. Termos `unrecognized` (o enriquecimento é apagado) e `failed` que nunca ficaram `ready` não têm áudio. Não têm áudio: definições, traduções, colocações, confusões comuns, notas e o resto do enriquecimento.

**RN-002 — Áudio do texto exato.** Um áudio é identificado pelo texto exato que fala, pela voz usada e pelo usuário. Dois textos com áudio iguais do mesmo usuário (ex.: a mesma frase como contexto e como frase própria) usam um único áudio. A comparação é pelo texto como está escrito: só o espaço no início e no fim é desconsiderado.

**RN-003 — Voz.** Uma única voz para todos os áudios: neural, natural, próxima de uma pessoa real, sotaque americano. Vozes sintéticas de aspecto robótico (vozes "padrão" dos serviços, voz do próprio aparelho) não atendem. O usuário não escolhe a voz nem o sotaque.

**RN-004 — Limite diário de custo.** Os áudios entram no **mesmo** limite diário do enriquecimento (RN-014 da E2), com as mesmas regras: o gasto do dia soma as chamadas de enriquecimento e de áudio; com o limite atingido, nenhuma geração nova começa e os textos permanecem na fila de áudio, no estado "gerando"; o processamento recomeça sozinho na virada do dia; uma chamada iniciada abaixo do limite pode terminar acima dele; limite zero pausa também o áudio.

Além do limite diário, uma **trava mensal** protege a franquia gratuita do serviço: com a trava ligada (padrão), nenhuma geração começa depois que os caracteres sintetizados no mês (de Brasília, somando todos os usuários) atingem o teto configurado (900 mil, abaixo da franquia de 1 milhão); os textos ficam "gerando" e o processamento recomeça no mês seguinte.

**RN-005 — Prioridade do enriquecimento.** Enquanto houver termos na fila de enriquecimento (`pending`), eles são processados antes de qualquer áudio. A fila de áudio só anda com a fila de enriquecimento vazia. Entre os áudios, a ordem é a de entrada na fila.

**RN-006 — Falhas.** Falhas transitórias do serviço de TTS (indisponibilidade, tempo esgotado, limite de requisições) são retentadas com espera crescente, até **3 tentativas** no total. Esgotadas as tentativas, o áudio fica como "falhou" e só volta à fila pelo pedido manual (RF-004) ou por uma nova mudança do texto (RF-002). Falhas de configuração (credencial inválida, voz inexistente) deixam o texto na fila, sem gastar tentativas, e são registradas como erro.

**RN-007 — Custo real.** Cada chamada ao serviço de TTS é registrada como as chamadas de IA da E2 (RF-020 da E2), com o número de caracteres e o custo calculado a partir do tamanho do texto, da franquia mensal e do preço do serviço, mantidos na configuração do sistema. O custo é o **real**: zero enquanto o mês estiver dentro da franquia configurada, preço de tabela no que passar dela. Uma chamada sem resposta tem custo zero.

**RN-008 — Reaproveitamento.** Um áudio gerado é guardado e reaproveitado em toda reprodução, em qualquer tela e dispositivo. Ele só é gerado de novo quando o texto muda (RN-002) ou por pedido manual após falha (RF-004).

**RN-009 — Isolamento por usuário.** Áudios, configurações de áudio e registros de chamada pertencem ao usuário autenticado (RN-012 da E1). Um usuário nunca obtém o áudio de outro, mesmo que conheça o endereço do arquivo: o acesso ao arquivo exige a sessão autenticada do dono, revogável como qualquer sessão (em vez de um endereço assinado que expira).

## 5. Dados de Entrada

### 5.1 Configurações de áudio (RF-010)

| Campo | Tipo | Obrigatório | Validações | Padrão | Origem |
|---|---|---|---|---|---|
| Tocar o termo automaticamente | booleano | Sim | — | desligado | Usuário |
| Tocar a frase automaticamente | booleano | Sim | — | desligado | Usuário |

### 5.2 Áudio (registrado pelo sistema)

| Campo | Descrição |
|---|---|
| Texto | O texto exato falado (RN-002) |
| Voz | Identificação da voz e do serviço usados |
| Estado | Gerando, disponível ou falhou (seção 6) |
| Tentativas | Número de tentativas da geração atual |
| Arquivo | Formato (MP3) e tamanho; a duração não é registrada (nenhuma tela usa) |
| Datas | Entrada na fila e conclusão |

Os dados de cada texto com áudio (termo, frase, ocorrência) já existem das entregas anteriores; esta entrega não cria campos preenchidos pelo usuário além das configurações.

## 6. Estados e Transições

### 6.1 Áudio de um texto

| Estado atual | Evento | Novo estado | Regra |
|---|---|---|---|
| (sem áudio) | Termo fica `ready`; texto novo ou alterado num termo `ready`; backlog | gerando (na fila) | RF-001 a RF-003 |
| gerando | Vez na fila, fila de enriquecimento vazia, gasto abaixo do limite | gerando (em geração) | RN-004, RN-005 |
| gerando | Limite atingido | gerando (aguarda o dia seguinte) | RN-004 |
| gerando | Geração concluída | disponível | — |
| gerando | Falha transitória, tentativas restantes | gerando (nova tentativa com espera crescente) | RN-006 |
| gerando | 3ª falha transitória | falhou | RN-006 |
| falhou | "Gerar áudio de novo" (limite não atingido) | gerando, tentativas zeradas | RF-004 |
| falhou ou gerando | Texto muda | o texto novo segue a primeira linha; o áudio antigo some se não for mais usado | RF-002, RF-011 |
| disponível | Texto deixa de existir em todo lugar | apagado | RF-011 |

"Gerando" é um único estado para o usuário, mostrado como "Áudio sendo gerado" (RF-005); as variações entre parênteses são internas.

### 6.2 Botão conforme o estado

| Estado do áudio | Botão de ouvir e de ouvir devagar | Reprodução automática |
|---|---|---|
| disponível | ativo | toca, se ligada (RF-010) |
| gerando | desativado, "Áudio sendo gerado" | não toca |
| falhou | desativado, "Não foi possível gerar o áudio"; no detalhe, "Gerar áudio de novo" | não toca |

## 7. Edge Cases e Tratamento de Erros

| Cenário | Comportamento | Mensagem ao usuário |
|---|---|---|
| Serviço de TTS fora do ar | Retentativas (RN-006) e depois "falhou" | "Não foi possível gerar o áudio" no botão; "Gerar áudio de novo" no detalhe |
| Limite diário atingido | Áudios ficam na fila até o dia seguinte | "Áudio sendo gerado" |
| "Gerar áudio de novo" com o limite atingido | Pedido recusado | "Limite diário de custo atingido. Tente amanhã ou aumente o limite nas configurações." (mesma mensagem da E2) |
| Captura nova enquanto o backlog de áudio é processado | O enriquecimento do termo novo passa à frente dos áudios (RN-005); os áudios do termo novo entram no fim da fila de áudio | — |
| Áudio consumiu o saldo do dia antes de uma captura | O termo capturado espera o dia seguinte para ser enriquecido (RN-004 vale para os dois) | Selo "Processando" da E2 |
| Frase editada enquanto o áudio antigo toca | A reprodução em andamento termina; o botão passa a "gerando" até o áudio novo ficar pronto | "Áudio sendo gerado" |
| Mesma frase em dois termos ou duas vezes no mesmo termo | Um único áudio (RN-002) | — |
| Arquivo do áudio não carrega no aparelho (rede, arquivo ausente no servidor) | O botão volta ao normal; um novo toque tenta de novo. Arquivo ausente no servidor volta sozinho à fila de áudio | "Não foi possível tocar o áudio." |
| Navegador bloqueia a reprodução automática | Nada toca; a revisão segue | — |
| Termo `ready` que vai para reprocessamento | Áudios atuais seguem disponíveis até o fim do reprocessamento; frases da IA substituídas perdem o áudio e as novas entram na fila (RF-001, RF-011) | — |
| Termo `unrecognized`, ou `failed` sem nunca ter ficado `ready` | Sem botões de áudio (RN-001) | — |
| Texto muito longo (frase de contexto no limite de tamanho da E1) | Gerado normalmente; o custo é proporcional ao tamanho (RN-007) | — |

## 8. Fora do Escopo

- Lacuna (cloze), regra de progressão entre exercícios e notas automáticas (F-08, q9): **em espera**, depois do áudio.
- Exportação JSON e Anki (F-14): **fim do MVP**.
- Sotaque configurável ou britânico (q7 resolvida: americano, sem opção de troca); escolha de voz pelo usuário.
- Exercício de escuta (F-08 nível 2) e cartão de pronúncia (F-09).
- Gravação e reprodução da própria voz, comparação com a referência e shadowing (F-10, Fase 2).
- Velocidades além de 1× e 0,75×; reprodução lenta do termo.
- Áudio na lista de termos e em definições, traduções e colocações.
- Geração no primeiro toque (sob demanda). Registrada como evolução possível se o app passar a ter muitos usuários e o custo de gerar tudo antes deixar de compensar.
- Revisão offline e cache de áudio para uso sem conexão (q12).
- Polimento visual (repaginação adiada).

## 9. Premissas e Dependências

- **Dependências:** termos, ocorrências, detalhe e edição da E1; enriquecimento, frases, fila, worker, limite de custo, registro de chamadas e tela de configurações da E2; cartão e sessão da E3.
- **Serviço de TTS:** Google Cloud Text-to-Speech, voz `en-US-Chirp3-HD-Achird`, escolhida pelo usuário depois de ouvir amostras reais de vários serviços ([ADR 0017](../adr/0017-tts-google-cloud-chirp3.md)). Isolado atrás do port `TTSProvider`.
- **Armazenamento dos arquivos:** disco da VPS (volume Docker), servido pela API com a sessão do dono, atrás do port `AudioStorage` ([ADR 0018](../adr/0018-audio-storage-vps-volume.md)). Object storage (Cloudflare R2) fica como caminho de migração.
- **Custo:** a voz escolhida custa US$ 30 por milhão de caracteres, com franquia gratuita de 1 milhão de caracteres por mês (confirmada no catálogo de preços em 2026-12-07). O uso previsto (backlog de ~390 termos e poucos termos por dia) fica dentro da franquia: custo real zero (RN-007), protegido pela trava mensal (RN-004).
- **Volume:** ~390 termos `ready` no início, crescendo poucos termos por dia.
- **Backup:** os arquivos de áudio são regerados a partir dos textos e ficam fora do backup externo (RF-015 da E1); confirmado no blueprint.
- **Navegadores:** reprodução lenta sem mudança de tom e pré-carregamento suportados pelos navegadores atuais do celular (Safari no iOS e Chrome no Android) e do desktop. Reprodução automática sujeita às regras de cada navegador (RF-010).
- **Online:** ouvir exige conexão.

## 10. Critérios de Aceite

1. Ao terminar o enriquecimento, o termo e todas as suas frases (contexto, IA e próprias) ganham áudio sem ação do usuário; os termos existentes também, aos poucos.
2. A voz soa natural, com sotaque americano, aprovada pelo usuário nas amostras do blueprint.
3. O detalhe do termo tem botão de ouvir no termo e em cada frase, e botão de ouvir devagar nas frases.
4. O cartão tem os botões de ouvir na frente e no verso; o áudio toca **sem atraso perceptível** numa sessão no celular, inclusive no cartão seguinte.
5. Com as opções de reprodução automática desligadas (padrão), nada toca sozinho; ligadas, o termo e/ou a frase tocam ao aparecer a frente.
6. Editar uma frase gera o áudio novo, e o botão mostra "Áudio sendo gerado" enquanto isso; o áudio antigo deixa de existir.
7. Botões de áudio inexistente aparecem desativados com o motivo; após 3 falhas, "Gerar áudio de novo" funciona.
8. O custo do áudio aparece no gasto do dia junto com o do enriquecimento; com o limite atingido, os áudios esperam o dia seguinte, e uma captura nova é enriquecida antes dos áudios pendentes.
9. Nenhum áudio de outro usuário é acessível, e o acesso a um arquivo exige a sessão do dono.

## 11. Questões em Aberto

Resolvidas no blueprint (2026-12-07):

1. ~~**Reserva para o enriquecimento:** a prioridade (RN-005) põe o enriquecimento à frente na fila, mas não reserva saldo. Se o backlog de áudio gastar o limite do dia, uma captura feita mais tarde só é enriquecida no dia seguinte (seção 7). Durante o backlog, o usuário pode aumentar o limite temporariamente. Avaliar com o uso se vale reservar parte do limite para o enriquecimento.~~ **Sem reserva:** com o custo real (RN-007), o áudio dentro da franquia não consome o limite diário; a prioridade (RN-005) continua valendo.
2. ~~**Franquia gratuita no gasto do dia:** o custo é registrado a preço de tabela (RN-007), o que pode fazer o limite atrasar o backlog mesmo com o uso real dentro da franquia gratuita do serviço. Revisar no blueprint, conforme o serviço escolhido.~~ **Custo real** (RN-007) e trava mensal (RN-004).
