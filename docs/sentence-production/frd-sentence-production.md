# FRD — Frases com termos sorteados (E5)

> Entrega **E5** do [plano de entregas](../delivery-plan.md#e5--frases-com-termos-sorteados). Funcionalidade: **F-20** (frases com termos sorteados), primeira etapa. Fluxo completo: este FRD é seguido de `feature-blueprint`.
> Depende da E1 ([FRD da captura](../term-capture/frd-term-capture.md)), da E2 ([FRD do enriquecimento](../term-enrichment/frd-term-enrichment.md)), da E3 ([FRD da revisão](../spaced-repetition/frd-spaced-repetition.md)) e da E4 ([FRD do áudio](../term-audio/frd-term-audio.md)); referências como "RN-014 da E2" apontam para esses documentos.
> **Versão 1.1 (2026-12-09):** questões técnicas da §11 resolvidas no [blueprint](blueprint-sentence-production.md) (§1.2, §1.3): gravação no formato de cada navegador, guardada como veio (MP4/AAC no Safari, WebM/Opus no Chrome); áudio da versão sugerida sintetizado na mesma requisição da avaliação, com o worker como reserva (RN-011); no máximo 2 chamadas por envio, cada uma com 15 s de tempo limite (RN-010); quantidade de termos lembrada no aparelho (`localStorage`, RF-002). §9: o comportamento do microfone na PWA do iOS foi confirmado. Decisões nas atualizações dos ADRs [0014](../adr/0014-postgres-queue-and-worker-service.md), [0015](../adr/0015-llm-provider-gemini.md), [0017](../adr/0017-tts-google-cloud-chirp3.md) e [0018](../adr/0018-audio-storage-vps-volume.md).

## 1. Visão Geral

Saber o significado de um termo não garante saber usá-lo. Nesta entrega, o app sorteia alguns termos que o usuário já está revisando, ele escreve uma frase com eles e a IA avalia a frase: se cada termo foi bem usado, o que corrigir, como soaria natural e quão natural ficou. O usuário ouve a versão sugerida, grava a própria leitura e se ouve, para treinar a pronúncia. Tudo fica num histórico.

É uma prática **separada da sessão de revisão**: não conta como revisão nem altera o agendamento FSRS.

**Conceitos:**

- **Termo elegível**: termo do usuário com cartão não suspenso cujo estado de domínio (RN-013 da E3) é `learning`, `review`, `mastered` ou `leech`.
- **Rodada**: um conjunto de termos sorteados e as tentativas de frase feitas com eles. A rodada passa a existir no primeiro envio (RN-007).
- **Tentativa**: um envio de texto dentro da rodada, com a avaliação da IA, o áudio da versão sugerida e, opcionalmente, uma gravação do usuário.
- **Versão sugerida**: o texto do usuário reescrito pela IA de forma natural, mantendo a ideia e os termos.
- **Gravação**: áudio da voz do usuário, gravado pelo microfone do dispositivo.
- **Dia** e **limite diário de custo**: os mesmos da E2 (RN-014 da E2).

## 2. Atores

| Ator | Papel |
|---|---|
| Usuário autenticado | Único ator. Sorteia termos, troca termos, escreve e reenvia frases, ouve a versão sugerida, grava e ouve a própria voz, consulta e exclui rodadas do histórico. Só enxerga os próprios dados. |
| Sistema | Sorteia os termos, chama a IA para avaliar, valida a resposta, registra o custo, gera o áudio da versão sugerida e guarda as rodadas. |
| Serviço de IA (externo) | Avalia o texto do usuário. O mesmo provedor do enriquecimento ([ADR 0015](../adr/0015-llm-provider-gemini.md)). |
| Serviço de TTS (externo) | Gera o áudio da versão sugerida, com a mesma voz da E4 ([ADR 0017](../adr/0017-tts-google-cloud-chirp3.md)). |

## 3. Requisitos Funcionais

### Rodada e sorteio

**RF-001 — Tela de prática.** O menu ganha o item "Praticar", que abre a tela de prática. A tela funciona no celular e no desktop.

**RF-002 — Quantidade de termos.** Antes de sortear, o usuário escolhe quantos termos quer: 2, 3 ou 4. O padrão é 3; a tela lembra a última escolha.

**RF-003 — Sortear.** Ao abrir a tela ou pedir um novo sorteio, o app sorteia a quantidade escolhida de termos elegíveis, seguindo a RN-001 e a RN-002. Cada termo aparece pelo seu texto atual, sem significado.

**RF-004 — Trocar um termo.** Antes do primeiro envio, cada termo sorteado tem a ação "Trocar", que o substitui por outro termo elegível que não esteja na rodada, pelas mesmas regras do sorteio. Se não houver outro termo disponível, a ação fica desativada.

**RF-005 — Sortear de novo.** Antes do primeiro envio, a ação "Sortear de novo" substitui todos os termos. Depois do primeiro envio, a mesma ação inicia uma **rodada nova** (os termos da rodada atual ficam fixos, RN-008).

**RF-006 — Ver significados.** Cada termo sorteado tem a ação "Ver significados", que mostra os sentidos do enriquecimento vigente do termo, como apoio para quem travou. A consulta não é registrada.

### Envio e avaliação

**RF-007 — Escrever e enviar.** O usuário escreve um texto em inglês com os termos e envia. O texto segue a seção 5.1. O app não confere se os termos aparecem no texto (RN-005).

**RF-008 — Avaliação.** Ao enviar, o app mostra um indicador de carregamento e espera a avaliação da IA, que é exibida na mesma tela com os blocos da RN-004, nesta ordem: por termo, correções, versão sugerida e naturalidade.

**RF-009 — Tentar de novo.** Depois da avaliação, o usuário pode editar o texto e reenviar. Cada envio avaliado vira uma nova tentativa da mesma rodada, com os mesmos termos. Não há limite de tentativas por rodada, além do limite diário de custo (RN-006).

**RF-010 — Falha na avaliação.** Se a avaliação falhar (RN-010), a tela mostra a mensagem de erro, mantém o texto digitado e oferece "Tentar de novo". Nada é salvo: nem a tentativa, nem a rodada, se for o primeiro envio.

### Áudio

**RF-011 — Ouvir a versão sugerida.** A versão sugerida tem botão de ouvir e botão 🐢 de velocidade 0,75×, com os mesmos estados do botão de áudio da E4 (RF-005 da E4: disponível, gerando, falhou). O áudio deve ficar disponível logo após a avaliação (RN-011).

**RF-012 — Gravar.** Depois da avaliação, a tentativa exibida tem o botão 🎙️ "Gravar". O usuário grava a própria leitura (a ideia é ler a versão sugerida, mas o app não verifica o que foi lido), até **30 segundos**; a gravação para sozinha no limite. Ao terminar, a gravação fica disponível para ouvir.

**RF-013 — Ouvir e regravar.** A gravação tem botão de ouvir. "Regravar" substitui a gravação da tentativa pela nova (RN-012). Só um áudio toca por vez, valendo também entre a gravação e a versão sugerida.

### Histórico

**RF-014 — Lista de rodadas.** A tela de histórico lista as rodadas, da mais recente para a mais antiga, com: data, termos, o texto da última tentativa e o rótulo de naturalidade dela.

**RF-015 — Detalhe da rodada.** Abrir uma rodada mostra os termos e todas as tentativas em ordem, cada uma com o texto enviado, a avaliação completa, a versão sugerida com áudio e a gravação, se houver. O histórico é só de leitura: não é possível reenviar nem gravar numa rodada antiga.

**RF-016 — Frases no detalhe do termo.** O detalhe do termo ganha a seção "Frases que você escreveu", com as rodadas em que o termo foi sorteado (texto da última tentativa e indicação ✅/⚠️/❌ do termo nela), cada uma com link para o detalhe da rodada. A seção não aparece se não houver rodadas.

**RF-017 — Excluir rodada.** No detalhe da rodada, o usuário pode excluir a rodada inteira, com confirmação ("Excluir esta rodada e suas gravações?"). A exclusão remove as tentativas, as avaliações e as gravações; o áudio da versão sugerida segue a regra de limpeza da E4 (RN-011).

## 4. Regras de Negócio

**RN-001 — Sorteio ponderado.** Entre os termos elegíveis, cada termo tem chance proporcional ao peso do seu estado de domínio:

| Estado | Peso |
|---|---|
| `leech` | 3 |
| `learning` | 2 |
| `review` | 2 |
| `mastered` | 1 |

Um termo não aparece duas vezes na mesma rodada. Os termos `new`, suspensos e sem cartão nunca entram.

**RN-002 — Evitar repetição.** Os termos das **3 últimas rodadas** salvas ficam de fora do sorteio. Se os termos elegíveis restantes não forem suficientes para a quantidade pedida, as vagas que faltam são completadas com termos dessas rodadas, pelo mesmo sorteio ponderado.

**RN-003 — Poucos termos elegíveis.** Se houver menos termos elegíveis do que a quantidade pedida, a rodada usa todos os que houver (mesmo que seja um só) e a tela avisa quantos foram sorteados. Se não houver nenhum, a tela mostra "Revise alguns cartões primeiro: só entram na prática termos que você já começou a revisar", com link para a revisão.

**RN-004 — Conteúdo da avaliação.**
- **Por termo**, para cada termo sorteado: uma marca ✅ (bem usado), ⚠️ (uso estranho, impreciso ou forçado) ou ❌ (errado ou ausente); o sentido em que foi usado, quando presente; e, quando não for ✅, uma explicação curta em pt-BR. Vale **qualquer sentido** correto do termo, inclusive formas flexionadas (*gave up* conta como *give up*).
- **Correções**: no máximo **3**, as mais importantes, cada uma com o trecho original, o trecho corrigido e uma explicação curta em pt-BR. Se não houver nada a corrigir, a lista fica vazia e a avaliação diz que o texto está correto.
- **Versão sugerida**: o texto reescrito de forma natural, mantendo a ideia do usuário e todos os termos sorteados. Se o texto já estiver natural, a versão sugerida pode ser igual a ele.
- **Naturalidade**: um de três rótulos, sem nota numérica: "Natural", "Compreensível, mas estranho" ou "Forçado".
- **Comentário geral**: no máximo 2 frases em pt-BR, com o ponto mais importante a melhorar (ou um reconhecimento, se estiver bom). A avaliação não inventa erro para ter o que dizer.
- Texto em português ou misturado não é bloqueado: a IA aponta isso no comentário e marca os termos conforme o uso.

**RN-005 — Sem checagem local.** O app não verifica se os termos aparecem no texto antes de enviar, porque flexões (*give up* → *gave up*, *grumpy* → *grumpier*) tornariam a checagem frágil. Termo ausente aparece como ❌ na avaliação.

**RN-006 — Limite diário de custo.** As avaliações entram no **mesmo** limite diário de custo de IA do enriquecimento (RN-014 da E2), sem limite próprio e sem prioridade sobre o enriquecimento. Antes de cada avaliação, se o gasto do dia já atingiu o limite, o envio é recusado com a mensagem "Limite diário de IA atingido. A prática volta amanhã." e o texto digitado é mantido. Vale a mesma tolerância: uma avaliação iniciada abaixo do limite pode terminar acima dele. Limite zero desativa as avaliações.

**RN-007 — Quando a rodada é salva.** A rodada só é salva quando a primeira tentativa é avaliada com sucesso. Sortear, trocar termos ou sair sem enviar não deixa registro.

**RN-008 — Termos fixos.** Depois do primeiro envio avaliado, os termos da rodada não mudam: "Trocar" deixa de existir e "Sortear de novo" inicia outra rodada.

**RN-009 — Registro da chamada.** Cada chamada de avaliação, com sucesso ou falha, é registrada como as chamadas de IA da E2 (RF-020 e RN-016 da E2), com operação própria, e entra no gasto do dia.

**RN-010 — Falhas e validação.** A resposta da IA é validada contra o formato da RN-004; resposta inválida conta como falha. Falhas transitórias (indisponibilidade, tempo esgotado, limite de requisições) podem ser retentadas automaticamente, desde que a espera total continue compatível com o usuário esperando na tela (detalhe no blueprint). Esgotadas as tentativas, ou em falha de configuração, vale a RF-010.

**RN-011 — Áudio da versão sugerida.** O áudio da versão sugerida segue as regras de áudio da E4: mesma voz (RN-003 da E4), áudio do texto exato com reaproveitamento (RN-002 e RN-008 da E4), trava mensal da franquia e limite diário (RN-004 da E4), falhas com retentativa e "Gerar áudio de novo" (RN-006 e RF-004 da E4), registro do custo real (RN-007 da E4) e limpeza quando o texto deixa de ser usado. Diferença: o áudio é pedido logo após a avaliação e deve ficar pronto em poucos segundos, sem esperar a fila do backlog nem o enriquecimento (a forma de garantir isso fica para o blueprint).

**RN-012 — Uma gravação por tentativa.** Cada tentativa guarda no máximo **uma** gravação: a última. Regravar substitui e apaga a anterior. Tentativas diferentes guardam gravações independentes.

**RN-013 — Gravações fora do backup.** As gravações não entram no backup externo. A perda delas, se o disco do servidor falhar, é aceita: são gravações de treino, e o valor principal está em ouvir na hora. O texto das rodadas e das avaliações fica no banco e entra no backup normal. Essa decisão é registrada no [ADR 0018](../adr/0018-audio-storage-vps-volume.md), com a possibilidade de incluí-las no backup no futuro.

**RN-014 — Termo alterado ou excluído depois.** A rodada guarda o texto de cada termo como ele estava no sorteio. Se o termo for editado, a rodada mantém o texto antigo; se for excluído, a rodada continua no histórico com o texto guardado e sem link para o termo. Suspender o termo ou mudar seu estado de domínio não afeta rodadas já salvas.

**RN-015 — Sem efeito na revisão.** Rodadas e tentativas não alteram cartões, notas, lapsos, estados de domínio nem o agendamento FSRS.

**RN-016 — Isolamento por usuário.** Rodadas, tentativas, gravações e registros de chamada pertencem ao usuário autenticado. Gravações só são servidas para a sessão do dono, como os áudios da E4 (RN-009 da E4).

## 5. Dados de Entrada

### 5.1 Texto da tentativa

| Campo | Tipo | Obrigatório | Validação | Origem |
|---|---|---|---|---|
| Texto | texto | sim | 1 a 400 caracteres após remover espaços nas pontas; até 2 frases (orientação na tela, não validada) | Usuário |

### 5.2 Rodada (registrada pelo sistema)

| Campo | Descrição |
|---|---|
| Termos | 1 a 4 termos, cada um com referência ao termo (vazia se excluído) e o texto do termo no sorteio |
| Criada em | Data e hora do primeiro envio avaliado (UTC) |

### 5.3 Tentativa (registrada pelo sistema)

| Campo | Descrição |
|---|---|
| Texto enviado | O texto da seção 5.1 |
| Avaliação | Os blocos da RN-004: resultado por termo, correções, versão sugerida, naturalidade e comentário geral |
| Áudio da versão sugerida | Referência ao áudio da E4 do texto exato da versão sugerida |
| Gravação | Opcional; arquivo de áudio de até 30 s, com data da gravação |
| Criada em | Data e hora da avaliação (UTC) |

### 5.4 Preferência

| Campo | Tipo | Padrão | Valores | Origem |
|---|---|---|---|---|
| Quantidade de termos | inteiro | 3 | 2, 3 ou 4 | Última escolha do usuário na tela (RF-002) |

## 6. Estados e Transições

### 6.1 Tela de prática

| Estado | Ação | Resultado |
|---|---|---|
| Sem termos elegíveis | — | Mensagem da RN-003; nada a fazer |
| Sorteada (sem envio) | Trocar termo / Sortear de novo | Continua em "Sorteada" com os termos novos |
| Sorteada (sem envio) | Enviar | "Avaliando" |
| Avaliando | Avaliação ok | "Avaliada"; rodada salva (se for o 1º envio) e tentativa salva |
| Avaliando | Falha ou limite atingido | Volta ao estado anterior, com mensagem e texto mantido; nada salvo |
| Avaliada | Editar e enviar | "Avaliando" (nova tentativa na mesma rodada) |
| Avaliada | Gravar / Regravar | Continua em "Avaliada"; gravação da tentativa substituída |
| Avaliada | Sortear de novo | "Sorteada" com rodada nova |

Sair da tela em "Sorteada" descarta o sorteio. Sair em "Avaliando" não cancela a avaliação no servidor: se ela terminar com sucesso, a tentativa é salva e aparece no histórico.

### 6.2 Gravação de uma tentativa

| Estado | Ação | Resultado |
|---|---|---|
| Sem gravação | Gravar | Gravando |
| Gravando | Parar ou 30 s | Com gravação |
| Gravando | Erro do microfone ou sair da tela | Estado anterior (gravação anterior mantida, se havia) |
| Com gravação | Regravar e concluir | Com gravação (nova substitui a antiga) |
| Qualquer | Excluir a rodada | Gravação apagada |

## 7. Edge Cases e Tratamento de Erros

| Cenário | Comportamento | Mensagem ao usuário |
|---|---|---|
| Nenhum termo elegível | Tela vazia com link para a revisão (RN-003) | "Revise alguns cartões primeiro: só entram na prática termos que você já começou a revisar" |
| Menos elegíveis que a quantidade pedida | Rodada com os que houver (RN-003) | "Só há X termo(s) disponível(is) para a prática" |
| Termo sorteado excluído ou suspenso antes do primeiro envio | Envio recusado; o termo fica marcado e pode ser trocado | "O termo *X* não está mais disponível. Troque-o para continuar." |
| Termo excluído depois da rodada salva | Rodada mantida com o texto guardado, sem link (RN-014) | — |
| Termo sem enriquecimento vigente ao "Ver significados" | Mostra que não há significados | "Este termo ainda não tem significados" |
| Texto vazio ou acima de 400 caracteres | Envio bloqueado na tela | "Escreva de 1 a 400 caracteres" |
| Limite diário de IA atingido | Envio recusado, texto mantido (RN-006) | "Limite diário de IA atingido. A prática volta amanhã." |
| IA indisponível ou resposta inválida | Nada salvo, texto mantido (RF-010) | "Não foi possível avaliar agora. Tente de novo." |
| Termo ausente no texto | Avaliado normalmente; termo marcado ❌ (RN-005) | — |
| Texto em português ou misturado | Avaliado; comentário aponta (RN-004) | — |
| Texto já correto e natural | Correções vazias; versão sugerida pode ser igual | Comentário de reconhecimento |
| Áudio da versão sugerida demora ou falha | Botão em "gerando" ou "falhou", com "Gerar áudio de novo" (RN-011) | Mesmas mensagens da E4 |
| Trava mensal do TTS atingida | Áudio da versão sugerida fica "gerando" até liberar, como na E4 | Mesma mensagem da E4 |
| Permissão de microfone negada | Gravação indisponível; o resto da tela funciona | "Permita o uso do microfone para gravar" |
| Navegador sem suporte a gravação | Botão 🎙️ desativado com motivo | "Gravação não disponível neste navegador" |
| Gravação chega a 30 s | Para sozinha e fica disponível | — |
| Falha ao salvar a gravação | Gravação anterior mantida | "Não foi possível salvar a gravação. Tente de novo." |
| Dois envios ao mesmo tempo (duas abas) | Cada um vira uma tentativa, se avaliado | — |
| Usuário sai da tela durante a avaliação | Avaliação continua; se der certo, fica no histórico (6.1) | — |

## 8. Fora do Escopo

- **Avaliação da gravação** (transcrição, pronúncia) e **frase só falada**, sem escrita: segunda etapa da F-20, na Fase 2 do roadmap, com F-09 e F-10 (depende de q15).
- **Influência no FSRS**: a prática não conta como revisão (RN-015). Reavaliar com o uso.
- **IA escolher um grupo de termos que combinam**: o sorteio é sempre do app.
- **Nota numérica** de naturalidade.
- **Backup das gravações** (RN-013).
- **Retomar uma rodada antiga** (reenviar ou gravar pelo histórico).
- **Meta diária, sequência (streak) ou número fixo de rodadas.**
- **Exportação das rodadas**: fica para a F-14, no fim do MVP.
- **Produção escrita de um termo só dentro da revisão** (F-08, item 4): continua na progressão de exercícios.
- **Repaginação de layout**: a tela usa os componentes atuais.

## 9. Premissas e Dependências

- **E3 em produção**: o estado de domínio (RN-013 da E3) e a suspensão definem os termos elegíveis.
- **E2 em produção**: provedor de IA, registro de chamadas e limite diário de custo (RN-014 e RN-016 da E2); os sentidos do enriquecimento vigente alimentam "Ver significados".
- **E4 em produção**: voz, armazenamento, trava mensal e regras de áudio reaproveitados para a versão sugerida (RN-011) e para servir as gravações.
- **Microfone na PWA do iOS**: o Safari permite gravar na PWA instalada. **Confirmado no blueprint (§1.3):** o iOS pede a permissão do microfone de novo a cada abertura do app instalado ([WebKit 215884](https://bugs.webkit.org/show_bug.cgi?id=215884)) e o microfone para quando o app vai para segundo plano; aceito como incômodo, não como bloqueio. O Safari grava MP4/AAC; uma gravação WebM feita no Chrome toca no iPhone a partir do iOS 17.4.
- **Espaço em disco**: estimativa de ~10 gravações/dia de ~150 KB, ~500 MB/ano no volume de áudio do servidor, sem limpeza automática.
- **Custo**: uma avaliação custa uma fração de centavo com o modelo atual; o áudio da versão sugerida (~100 caracteres) fica dentro da franquia mensal do TTS.

## 10. Critérios de Aceite

1. Com termos em `learning`, `review`, `mastered` e `leech`, o sorteio nunca traz termos `new`, suspensos ou sem cartão, e não repete termo na rodada.
2. Em muitos sorteios, termos `leech` aparecem com mais frequência que `mastered`, e os termos das 3 últimas rodadas só voltam quando faltam alternativas.
3. Antes do primeiro envio, é possível trocar um termo e sortear tudo de novo; depois, os termos ficam fixos.
4. No celular, o usuário envia uma frase e recebe a avaliação em poucos segundos, com marca por termo, até 3 correções, versão sugerida, rótulo de naturalidade e comentário em pt-BR.
5. Uma frase sem um dos termos marca esse termo como ❌; uma frase correta não recebe correções inventadas.
6. Editar e reenviar cria nova tentativa na mesma rodada; o histórico mostra todas.
7. Falha da IA ou limite atingido mantém o texto digitado e não salva nada.
8. A versão sugerida toca com a voz da E4, também a 0,75×.
9. No iPhone (PWA instalada), o usuário grava até 30 s, ouve e regrava; só a última gravação fica na tentativa.
10. O detalhe do termo lista as rodadas em que ele apareceu, com link; excluir a rodada remove tentativas e gravações.
11. Nenhuma prática altera cartões, lapsos ou agendamento.

## 11. Questões em Aberto

Nenhuma questão de produto ficou aberta. As decisões técnicas abaixo foram **resolvidas no blueprint** (versão 1.1, nota no topo): o formato de áudio da gravação por navegador; como garantir o áudio da versão sugerida em poucos segundos (RN-011); a política de retentativa da avaliação síncrona (RN-010); e onde a preferência de quantidade de termos é guardada (RF-002).
