# FRD — Escada de exercícios na revisão

> Bloco **em espera** do [plano de entregas](../delivery-plan.md#em-espera--lacuna-múltipla-escolha-e-progressão-de-exercício) (lacuna, múltipla escolha e progressão). Funcionalidade: **F-08** (tipos de exercício e progressão), sem a produção escrita. Resolve a **q9** do overview (regra de progressão entre tipos de exercício). Fluxo completo: este FRD é seguido de `feature-blueprint`.
> Depende da E2 ([FRD do enriquecimento](../term-enrichment/frd-term-enrichment.md)), da E3 ([FRD da revisão](../spaced-repetition/frd-spaced-repetition.md)), da E4 ([FRD do áudio](../term-audio/frd-term-audio.md)) e da F-21 ([FRD de vários idiomas](../multi-language/frd-multi-language.md)); referências como "RN-001 da E3" apontam para esses documentos.
> **Versão 1.1 (2026-12-16).** Ajustes do blueprint: a escuta respeita a reprodução automática (RF-007, RN-015) e o desfazer mantém a frase de lacuna já gerada (RN-010, §6.3).

## 1. Visão Geral

Hoje todo cartão aparece na revisão do mesmo jeito: o usuário vê o termo numa frase, tenta lembrar o significado, revela o verso e se autoavalia (reconhecimento). Esta funcionalidade transforma a revisão numa **escada**: o exercício de cada cartão depende de quão firme está a memória dele. Um termo recém-aprendido aparece como **múltipla escolha**; quando se firma, como **escuta** ou **reconhecimento**; quando está estável, como **lacuna**, em que o usuário precisa produzir o termo numa frase nova. Errar faz o cartão descer de degrau.

O objetivo é levar cada termo do reconhecimento passivo à produção ativa, dentro da revisão diária que o usuário já faz, sem aumentar o tempo de estudo.

**Conceitos:**

- **Degrau**: o grupo de exercícios que um cartão recebe, calculado pela estabilidade FSRS do cartão (RN-001).
- **Exercício**: a forma como o cartão aparece numa revisão: múltipla escolha, escuta, reconhecimento ou lacuna.
- **Reconhecimento**: o exercício atual da E3 (RF-005 a RF-007 da E3), sem mudança.
- **Distratores**: três traduções curtas em pt-BR, plausíveis e erradas, usadas como opções falsas na múltipla escolha.
- **Frase de lacuna**: frase nova, gerada pela IA para um cartão, com o termo escondido em 1 a 3 partes, a tradução da frase em pt-BR e as respostas aceitas.
- **Nota sugerida**: a nota que o app propõe nos exercícios com correção automática; o usuário pode escolher outra.
- **Material do exercício**: os distratores e a frase de lacuna (com seu áudio), gerados antes da revisão.
- **Dia** e **limite diário de custo**: os mesmos da E2 (RN-014 da E2).

## 2. Atores

| Ator | Papel |
|---|---|
| Usuário autenticado | Único ator. Revisa os cartões com o exercício escolhido pelo app, responde, aceita ou troca a nota sugerida, troca o exercício para reconhecimento e desfaz a última nota. Só enxerga os próprios dados. |
| Sistema | Calcula o degrau, escolhe o exercício, gera o material do exercício em segundo plano, corrige respostas, sugere notas e registra as revisões. |
| Serviço de IA (externo) | Gera distratores e frases de lacuna. O mesmo provedor do enriquecimento ([ADR 0015](../adr/0015-llm-provider-gemini.md)). |
| Serviço de TTS (externo) | Gera o áudio das frases de lacuna, com a voz do idioma (RF-014 da F-21). |

## 3. Requisitos Funcionais

### Escolha do exercício

**RF-001 — Exercício pelo degrau.** Cada cartão apresentado na revisão (sessão do dia e "Continuar revisando", RF-011 da E3) vem com um exercício, escolhido pelo degrau do cartão (RN-001) e pela alternância do degrau do meio (RN-002). A ordem da sessão, os limites diários e os demais comportamentos da E3 não mudam.

**RF-002 — Reconhecimento como reserva.** Quando o exercício escolhido não pode ser montado (RN-003), o cartão aparece como reconhecimento, sem aviso e sem bloquear a revisão.

**RF-003 — Trocar para reconhecimento.** Na múltipla escolha, na escuta e na lacuna, antes de responder, o cartão tem a ação "Trocar para reconhecimento", que reapresenta o mesmo cartão como reconhecimento, para uma revisão rápida (ex.: sem digitar ou sem fone). A troca vale só para essa apresentação, não penaliza o cartão e não gasta o material do exercício (RN-011).

**RF-004 — Fim comum.** Todo exercício termina mostrando o verso atual do cartão (RF-006 da E3) e os quatro botões de nota com a prévia dos intervalos (RF-007 da E3). Nos exercícios com correção automática, a nota sugerida aparece destacada (RF-012).

### Múltipla escolha

**RF-005 — Frente da múltipla escolha.** A frente mostra o termo e a frase da frente (RN-001 da E3), como no reconhecimento, e **4 opções**: a tradução curta em pt-BR do sentido certo (RN-004) e os 3 distratores do termo, em ordem embaralhada a cada apresentação.

**RF-006 — Responder.** Ao tocar numa opção, o app mostra o resultado na hora: a opção certa em verde e, se o usuário errou, a escolhida em vermelho. Em seguida, mostra o verso e os botões com a nota sugerida (RN-007).

### Escuta

**RF-007 — Frente da escuta.** A frente mostra só o controle de áudio da frase da frente (RN-001 da E3), sem o termo nem o texto da frase. O áudio toca sozinho quando o cartão aparece se a reprodução automática de frases estiver ligada (RF-010 da E4); desligada, a frente mostra o botão de tocar em destaque e nada toca sem um toque do usuário. O áudio pode ser repetido, inclusive a 0,75× (RF-008 da E4).

**RF-008 — Revelar a escuta.** Revelar a escuta mostra o termo e a frase escrita, como na frente do reconhecimento, seguidos do verso. O usuário se autoavalia, como no reconhecimento.

### Lacuna

**RF-009 — Frente da lacuna.** A frente mostra a frase de lacuna com 1 a 3 campos de texto no lugar das partes do termo, as palavras entre as partes visíveis, e, abaixo, a tradução da frase inteira em pt-BR, com o trecho correspondente ao termo destacado. Exemplo: "Don't \_\_\_ it \_\_\_ now, you're almost there." / "Não **desista** agora, você está quase lá." No celular, o "próximo" do teclado passa de um campo para o seguinte, e o último envia a resposta.

**RF-010 — Dica.** A ação "Dica" mostra, em cada parte, a primeira letra e o número de letras (*g\_\_\_ … u\_*); no coreano, a primeira sílaba (포\_\_). Usar a dica limita a nota sugerida (RN-008).

**RF-011 — Responder a lacuna.** Ao enviar, o app corrige a resposta (RN-008) e mostra o resultado na frase: certo, quase (com a forma esperada) ou errado (com a resposta esperada destacada). Depois do envio, aparecem o áudio da frase completa (que toca sozinho se a reprodução automática de frases estiver ligada, RF-010 da E4), o verso e os botões com a nota sugerida. Antes do envio, a lacuna não tem áudio.

### Notas e registro

**RF-012 — Nota sugerida.** Na múltipla escolha e na lacuna, os quatro botões aparecem com a nota sugerida destacada. Um toque em qualquer botão registra a nota, como na E3; no desktop, as teclas 1 a 4 continuam valendo e Enter registra a nota sugerida. A escuta e o reconhecimento não têm nota sugerida.

**RF-013 — Registrar o exercício.** Cada revisão registra, além do que a E3 já registra (seção 5.3 da E3): o exercício apresentado, se houve troca para reconhecimento, a nota sugerida (quando houver), a resposta do usuário (opção escolhida ou texto digitado) e se a dica foi usada.

**RF-014 — Desfazer.** Desfazer a última nota (RF-009 da E3) funciona como hoje e reapresenta o cartão com o mesmo exercício e o mesmo material: a mesma frase de lacuna e as mesmas opções.

### Material do exercício

**RF-015 — Gerar distratores.** O sistema gera, em segundo plano, os distratores dos termos cujo cartão está no degrau da múltipla escolha (RN-009): quando o termo fica pronto pela primeira vez, quando um cartão desce para esse degrau e, depois desta entrega, para os cartões que já estão no degrau.

**RF-016 — Gerar frase de lacuna.** O sistema gera, em segundo plano, uma frase de lacuna para cada cartão no degrau da lacuna que não tenha uma guardada (RN-010): quando uma revisão leva o cartão a esse degrau, depois que a frase guardada é usada e o cartão continua no degrau e, depois desta entrega, para os cartões que já estão no degrau. O áudio da frase é gerado em seguida.

## 4. Regras de Negócio

**RN-001 — Degrau pela estabilidade.** O degrau é calculado a cada leitura, pela estabilidade FSRS do cartão (nunca gravado):

| Estabilidade | Degrau | Exercícios |
|---|---|---|
| Cartão novo (sem nota) ou abaixo de **7 dias** | 1 | Múltipla escolha |
| De 7 a menos de **14 dias** | 2 | Escuta e reconhecimento, alternados (RN-002) |
| 14 dias ou mais | 3 | Lacuna |

- Os limiares são configuração do sistema (operador), sem tela; mudá-los reclassifica todos os cartões na hora.
- O cartão sobe quando acertos aumentam a estabilidade e desce quando um erro (Again) a reduz. Como a estabilidade só cai com Again, o degrau não oscila sem erro.
- O degrau não depende do estado de domínio: `leech` e `mastered` seguem a mesma tabela. O estado de domínio, as barras de força e o agendamento continuam como na E3.

**RN-002 — Alternância no degrau 2.** No degrau 2, se a revisão anterior do cartão foi uma escuta, o exercício é reconhecimento; em qualquer outro caso, é escuta. Uma escuta trocada para reconhecimento (RF-003) conta como reconhecimento.

**RN-003 — Quando o exercício cai para reconhecimento.**
- **Múltipla escolha**: o termo não tem distratores prontos.
- **Escuta**: a frente não tem frase (o termo não tem frases de contexto nem da IA) ou o áudio da frase não está disponível.
- **Lacuna**: o cartão não tem frase de lacuna pronta, ou o áudio dela ainda não existe.

**RN-004 — Opção certa da múltipla escolha.** A opção certa é a tradução curta em pt-BR do sentido em destaque no verso (RN-002 da E3). Quando não há sentido em destaque (frase sem sentido associado ou frente só com o termo), vale o sentido mais frequente. As opções são sempre em pt-BR, em qualquer idioma e nível.

**RN-005 — Qualidade dos distratores.** Os 3 distratores são traduções curtas em pt-BR, do mesmo tipo do termo (verbo para verbo, expressão para expressão), plausíveis para quem não conhece o termo e **erradas para todos os sentidos** do termo: nenhum pode ser sinônimo ou tradução de algum sentido do enriquecimento vigente. Pelo menos dois têm tamanho parecido com o da opção certa do primeiro sentido, para o tamanho não entregar a resposta (2026-12-25). São os mesmos para todos os sentidos do termo e são reusados em todas as apresentações, enquanto o enriquecimento e a versão do prompt não mudarem.

**RN-006 — Frase de lacuna.** A frase de lacuna:
- treina o sentido da próxima frase do rodízio da frente (RN-001 e RN-002 da E3) no momento da geração; sem sentido associado, o sentido mais frequente;
- é nova (não repete as frases de exemplo nem as de contexto do termo), adequada ao nível atual do usuário no idioma e coerente com os interesses dele (RF-019 da E2);
- traz o termo numa forma natural para a frase (flexionado ou não), escondido em **1 a 3 partes**; quando o termo admite uma palavra no meio (*give it up*, *pick her up*, 마음에 안 들어요), a IA varia entre a forma junta e a separada ao longo das gerações;
- traz a tradução da frase inteira em pt-BR, com o trecho do termo identificado, e as respostas aceitas: a forma exata de cada parte e as outras formas válidas do termo.

**RN-007 — Nota sugerida da múltipla escolha.**

| Resultado | Cartão em aprendizado ou reaprendizado | Cartão em revisão |
|---|---|---|
| Errou | Again | Again |
| Acertou | Good | Hard |

O acerto vale Hard em revisão porque escolher entre opções é mais fácil que lembrar sem ajuda. Nos passos de aprendizado e reaprendizado, vale Good porque, nesses passos, Hard repete o passo e o cartão nunca se formaria.

**RN-008 — Correção e nota sugerida da lacuna.** Antes de comparar, a resposta é normalizada: maiúsculas e minúsculas, espaços extras e pontuação são ignorados, e o texto passa pela normalização Unicode da F-21 (RN-006 da F-21). As partes são avaliadas em conjunto:

| Resposta | Exemplo (esperado: *gave … up*) | Resultado | Nota sugerida |
|---|---|---|---|
| Forma exata de todas as partes, sem dica | *gave … up* | Certo | Good |
| Forma exata com dica | *gave … up* | Certo | Hard |
| Outra forma válida do termo | *give … up*, *giving … up* | Quase: "Certo! Na frase, a forma é *gave up*" | Hard |
| Um erro de digitação no total das partes | *gave … uo* | Quase: "Quase! Era *gave up*" | Hard |
| Qualquer outra resposta, ou em branco | *quit* | Errado | Again |

- Em cartão em aprendizado ou reaprendizado, toda nota sugerida Hard da tabela vira **Good** (mesmo motivo da RN-007).
- **Erro de digitação**: uma letra a mais, a menos, trocada ou duas letras vizinhas invertidas, só quando a resposta esperada tem **4 letras ou mais** no total; no coreano, um componente da sílaba (consoante ou vogal) diferente, só quando a resposta esperada tem **2 sílabas ou mais**. Os limites podem ser calibrados no blueprint.
- Não há nota Easy por rapidez: o usuário pode escolher Easy (RF-012).

**RN-009 — Quando gerar distratores.** Só são gerados distratores para termos com cartão **não suspenso** no degrau 1 e sem distratores válidos. Termos com cartão nos degraus 2 e 3 não geram distratores; se o cartão descer depois, eles são gerados nesse momento (até lá, RN-003).

**RN-010 — Quando gerar a frase de lacuna.** Só é gerada frase de lacuna para cartão **não suspenso** no degrau 3 sem frase guardada. Só se gera frase para cartão **sem nenhuma** frase não usada; com mais de uma (depois de um desfazer), a lacuna usa a mais antiga. A frase é usada quando uma nota é registrada com ela; desfazer essa nota a devolve como não usada (RF-014), e a frase seguinte, se já gerada, continua guardada para a próxima lacuna.

**RN-011 — Material guardado.** Distratores e frase de lacuna ficam guardados até serem usados (frase) ou invalidados, inclusive quando o cartão muda de degrau ou o exercício é trocado (RF-003). São **descartados** quando o enriquecimento do termo muda (reprocessamento, edição do enriquecimento ou do texto do termo, RF-003, RF-004 e RF-007 da E2), e então gerados de novo se o cartão ainda estiver no degrau. Excluir ou fundir o termo apaga o material junto com o cartão.

**RN-012 — Prioridade e custo.** A geração do material usa o mesmo limite diário de custo de IA (RN-014 da E2) e o mesmo registro de chamadas (RF-020 e RN-016 da E2), com operações próprias. Ordem de prioridade no processamento em segundo plano: enriquecimento, depois material do exercício (cartões que vencem antes primeiro), depois áudio. Com o limite atingido, a geração espera o dia seguinte e os cartões afetados caem para reconhecimento (RN-003). O áudio da frase de lacuna segue as regras de áudio da E4 (voz, trava mensal da franquia, falhas, custo real e limpeza: RN-002 a RN-008 e RF-011 da E4).

**RN-013 — Validação do material.** A resposta da IA é validada antes de ser guardada; resposta inválida conta como falha, com as retentativas da E2 (RN-008 e RN-009 da E2). Regras mínimas: 3 distratores distintos, não vazios e diferentes da tradução de qualquer sentido do termo; frase de lacuna com 1 a 3 partes, cada parte presente na frase na posição indicada, e as partes juntas formando uma forma do termo.

**RN-014 — Coreano.**
- A lacuna esconde só a forma do termo; partículas e palavras que não fazem parte do termo ficam visíveis.
- A forma de dicionário (ex.: 포기하다 quando a frase pede 포기했어요) conta como "outra forma válida" (RN-008).
- A resposta é aceita só em Hangul; romanização é tratada como resposta errada (RN-012 da F-21).
- A tradução da frase e as opções da múltipla escolha são em pt-BR; a romanização continua só no verso (RF-011 da F-21).

**RN-015 — Reprodução automática por exercício.**

| Exercício | Na frente |
|---|---|
| Múltipla escolha e reconhecimento | Como hoje (RF-010 da E4) |
| Escuta | Só a frase, se a reprodução automática de frases estiver ligada (RF-007) |
| Lacuna | Nenhum áudio; o da frase completa vem depois do envio (RF-011) |

**RN-016 — Isolamento por usuário.** Distratores, frases de lacuna, áudios e registros pertencem ao usuário dono do termo e só são servidos para a sessão dele.

## 5. Dados de Entrada

### 5.1 Respostas do usuário

| Campo | Tipo | Obrigatório | Validação | Origem |
|---|---|---|---|---|
| Opção escolhida (múltipla escolha) | uma das 4 opções | sim | — | Usuário |
| Texto de cada parte (lacuna) | texto | não (em branco conta como errado) | até 100 caracteres por parte | Usuário |
| Dica usada (lacuna) | sim/não | — | — | Usuário |
| Nota | Again, Hard, Good ou Easy | sim | — | Usuário (pode aceitar a sugerida) |

### 5.2 Distratores (gerados pelo sistema, por termo)

| Campo | Descrição |
|---|---|
| Opções | 3 traduções curtas em pt-BR (RN-005) |
| Enriquecimento de origem | O enriquecimento vigente na geração (para o descarte da RN-011) |
| Gerados em | Data e hora (UTC) |

### 5.3 Frase de lacuna (gerada pelo sistema, por cartão)

| Campo | Descrição |
|---|---|
| Frase | Texto completo, com as posições das 1 a 3 partes do termo |
| Respostas aceitas | Forma exata de cada parte e outras formas válidas do termo |
| Tradução | Frase em pt-BR, com o trecho do termo identificado |
| Sentido | Sentido do termo treinado (RN-006) |
| Áudio | Referência ao áudio da frase completa (E4) |
| Enriquecimento de origem | Para o descarte da RN-011 |
| Gerada em / usada em | Data e hora (UTC); "usada em" vazio enquanto não usada |

### 5.4 Revisão (acréscimos ao histórico da E3)

| Campo | Descrição |
|---|---|
| Exercício | Múltipla escolha, escuta, reconhecimento ou lacuna (o apresentado por último) |
| Trocado | Se o usuário trocou para reconhecimento (RF-003) |
| Nota sugerida | Quando houver (RN-007, RN-008) |
| Resposta | Opção escolhida ou texto de cada parte |
| Dica usada | Na lacuna |
| Frase de lacuna | Referência, na lacuna |

### 5.5 Configuração do sistema

| Campo | Padrão | Origem |
|---|---|---|
| Limiar do degrau 2 | 7 dias | Operador (variável de ambiente) |
| Limiar do degrau 3 | 14 dias (21 até 2026-12-23) | Operador (variável de ambiente) |

## 6. Estados e Transições

### 6.1 Degrau do cartão (derivado)

| Situação | Ação | Resultado |
|---|---|---|
| Degrau 1 | Acertos levam a estabilidade a 7 d ou mais | Degrau 2 |
| Degrau 2 | Acertos levam a estabilidade a 14 d ou mais | Degrau 3; frase de lacuna pedida (RF-016) |
| Degrau 2 ou 3 | Again reduz a estabilidade abaixo do limiar | Desce ao degrau correspondente; distratores pedidos se o cartão chegar ao degrau 1 sem eles |
| Qualquer | Operador muda um limiar | Degrau recalculado na hora |

### 6.2 Apresentação de um cartão

| Estado | Ação | Resultado |
|---|---|---|
| Frente (múltipla escolha) | Tocar numa opção | Resultado + verso + nota sugerida |
| Frente (escuta) | Revelar | Termo, frase escrita e verso |
| Frente (lacuna) | Dica | Frente com as dicas; nota sugerida limitada a Hard |
| Frente (lacuna) | Enviar | Resultado + áudio + verso + nota sugerida |
| Frente (múltipla escolha, escuta ou lacuna) | Trocar para reconhecimento | Frente do reconhecimento; material não gasto |
| Verso | Nota | Revisão registrada; próximo cartão |
| Próximo cartão | Desfazer | Volta o cartão anterior com o mesmo exercício e material |

### 6.3 Frase de lacuna

| Estado | Ação | Resultado |
|---|---|---|
| Inexistente | Cartão chega ao degrau 3 (não suspenso) | Gerando |
| Gerando | IA ok + áudio pronto | Pronta |
| Gerando | Falha, limite de custo ou trava do TTS | Continua pendente; cartão cai para reconhecimento até ficar pronta |
| Pronta | Nota registrada na lacuna | Usada; nova frase pedida se o cartão continuar no degrau 3 |
| Usada | Desfazer a nota | Pronta de novo, e é a próxima apresentada; a frase seguinte, se já gerada, continua guardada |
| Pronta | Enriquecimento muda | Descartada; nova frase pedida se o cartão estiver no degrau 3 |
| Pronta | Cartão sai do degrau, é suspenso ou o exercício é trocado | Continua pronta |

## 7. Edge Cases e Tratamento de Erros

| Cenário | Comportamento | Mensagem ao usuário |
|---|---|---|
| Material ainda não gerado (termo acabou de ficar pronto, worker atrasado) | Reconhecimento (RN-003) | — |
| Limite diário de IA atingido | Geração espera o dia seguinte; cartões caem para reconhecimento (RN-012) | — |
| Trava mensal do TTS atingida | Frase de lacuna sem áudio não é usada; reconhecimento (RN-003) | — |
| Termo sem nenhuma frase | Múltipla escolha mostra só o termo; escuta cai para reconhecimento | — |
| Frase da frente sem sentido associado | Opção certa = sentido mais frequente (RN-004) | — |
| Enriquecimento reprocessado ou editado | Material descartado e gerado de novo (RN-011) | — |
| Resposta da lacuna em branco | Errado, nota sugerida Again | "A resposta era *gave up*" |
| Resposta romanizada no coreano | Errado (RN-014) | "A resposta era 포기했어요" |
| Resposta correta, mas outro termo que serviria na frase (*quit* em vez de *give up*) | Errado; a tradução em destaque indica o termo esperado | "A resposta era *gave up*" |
| Sem fone ou sem querer digitar | Trocar para reconhecimento (RF-003) | — |
| Áudio da escuta não toca (navegador bloqueou a reprodução automática) | Controle de áudio visível para tocar manualmente | — |
| Cartão revisado em duas abas | Mesma regra de concorrência da E3 (RN-011 da E3) | Mesma mensagem da E3 |
| Termo excluído ou fundido com material guardado | Material apagado junto com o cartão (RN-011) | — |
| Cartão suspenso | Fora da revisão; nada é gerado para ele; material guardado é mantido | — |

## 8. Fora do Escopo

- **Produção escrita de um termo** na revisão (F-08, item 4): custo e tempo por cartão; a F-20 cobre a escrita.
- **Treino livre** desses exercícios na aba "Praticar", fora do agendamento: registrado como ideia ([I-08](../ideas.md)).
- **Nota Easy por rapidez** na lacuna.
- **Limiares configuráveis pela interface** e preferência por tipo de exercício (ex.: "sem lacuna no celular"): o botão de troca cobre o caso.
- **Mostrar o degrau ou o próximo exercício** na lista ou no detalhe do termo.
- **Cartão de pronúncia e avaliação de áudio** (F-09).
- **Reforço de termos `leech` pela IA** (nova mnemônica, imagem): F-04.
- **Repaginação de layout**: as telas usam os componentes atuais.

## 9. Premissas e Dependências

- **E3 em produção**: cartão, estabilidade, fases de aprendizado, rodízio da frente, sentido em destaque, desfazer e histórico de revisões.
- **E2 em produção**: provedor de IA, sentidos com tradução curta em pt-BR, registro de chamadas e limite diário de custo.
- **E4 em produção**: áudio das frases da frente (usado na escuta) e regras de áudio (usadas na frase de lacuna).
- **F-21 em produção**: idioma do termo, nível por idioma, normalização Unicode, regras do coreano e voz por idioma.
- **Simulação do FSRS** (parâmetros padrão da biblioteca, retenção 0,90, passos de 1 e 10 min, acertando tudo): múltipla escolha nos dias 0, 0 e 2; degrau 2 uma vez (dia 10); primeira lacuna perto do dia 36. Erros e notas Hard acrescentam apresentações. Os limiares serão ajustados com o uso, pelo registro do exercício (RF-013).
- **Custo estimado**: ~US$ 0,0007 por frase de lacuna e ~US$ 0,0005 por conjunto de distratores, com o modelo atual. Antes do deploy, contar os cartões de produção por degrau para estimar o backlog inicial. O áudio das frases de lacuna (~100 caracteres) fica dentro da franquia mensal do TTS.

## 10. Critérios de Aceite

1. Um cartão novo aparece como múltipla escolha; com a estabilidade entre 7 e 14 dias, alterna escuta e reconhecimento, começando pela escuta; com 14 dias ou mais, aparece como lacuna. Mudar um limiar muda o exercício na hora.
2. A múltipla escolha mostra 4 opções em pt-BR, com a certa correspondendo ao sentido em destaque no verso, e nenhum distrator é tradução de outro sentido do termo.
3. Acertar a múltipla escolha num cartão novo sugere Good e o cartão se forma pelos passos normais; acertar em revisão sugere Hard; errar sugere Again.
4. A escuta toca a frase sozinha quando a reprodução automática de frases está ligada (desligada, espera o toque), sem mostrar texto, e revelar mostra a frase e o verso.
5. A lacuna aceita a forma exata (Good), outra forma ou um erro de digitação (Hard), acerto com dica (Hard) e recusa o resto (Again); com termo separável, aparecem frases com a forma separada (*give it up*) em várias gerações.
6. No coreano, a lacuna aceita a forma de dicionário como "quase", recusa romanização e mantém as partículas visíveis.
7. "Trocar para reconhecimento" funciona nos três exercícios, sem penalidade, e a mesma frase de lacuna reaparece na próxima vez.
8. Desfazer uma lacuna reapresenta a mesma frase; desfazer uma múltipla escolha reapresenta as mesmas opções.
9. Sem material pronto (inclusive com o limite diário atingido), o cartão aparece como reconhecimento, sem erro.
10. Distratores e frases de lacuna só são gerados para cartões no degrau correspondente; reprocessar o termo descarta e gera de novo.
11. A frase de lacuna toca com a voz do idioma, só depois do envio.
12. No celular Android (PWA), a lacuna com 2 partes é preenchida passando de um campo ao outro pelo teclado, inclusive com o teclado coreano.

## 11. Questões em Aberto

Nenhuma questão de produto ficou aberta. Ficam para o blueprint: o formato da resposta da IA e dos prompts por idioma; como o worker encontra os cartões que precisam de material (incluindo o backlog do deploy); o cálculo exato do erro de digitação (RN-008); e como a sessão sem estado (ADR 0016) leva o exercício e o material junto com o próximo cartão.
