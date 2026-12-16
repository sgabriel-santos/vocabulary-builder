# FRD — Vários idiomas de estudo (coreano primeiro)

> Funcionalidade nova: **F-21** (vários idiomas de estudo). Entra antes do bloco em espera do [plano de entregas](../delivery-plan.md) (lacuna, múltipla escolha e progressão), que passa a ser especificado já considerando vários idiomas. Fluxo completo: este FRD é seguido de `feature-blueprint`.
> Depende da E1 ([FRD da captura](../term-capture/frd-term-capture.md)), da E2 ([FRD do enriquecimento](../term-enrichment/frd-term-enrichment.md)), da E3 ([FRD da revisão](../spaced-repetition/frd-spaced-repetition.md)), da E4 ([FRD do áudio](../term-audio/frd-term-audio.md)) e da E5 ([FRD das frases](../sentence-production/frd-sentence-production.md)); referências como "RN-014 da E2" apontam para esses documentos.
> **Versão 1.2 (2026-12-10):** critério 7 no Android, o celular que os usuários usam (não iPhone). **Versão 1.1 (2026-12-10):** questões da seção 11 resolvidas no [blueprint](blueprint-multi-language.md) (§1.2) e implementação concluída; decisão registrada no [ADR 0019](../adr/0019-study-languages-as-courses.md). Versão 1.0 (2026-12-10).

## 1. Visão Geral

Até aqui o app supõe um falante de português aprendendo inglês. Esta funcionalidade transforma o idioma estudado em um **curso**: cada termo pertence a um idioma, o usuário escolhe o **idioma ativo** num seletor e o app inteiro (lista, revisão, prática, contadores) passa a mostrar só aquele idioma. O primeiro idioma novo é o **coreano**, para que uma segunda usuária, iniciante em coreano, use o app e dê feedback.

O app fica preparado para outros idiomas: incluir um idioma novo exige apenas código e configuração (prompt, voz e campos específicos do idioma), sem mudar as telas nem o modelo.

O idioma nativo continua fixo em pt-BR: traduções, explicações, feedback da IA e interface.

**Conceitos:**

- **Idioma suportado**: idioma que o app sabe enriquecer, falar e avaliar. Nesta entrega: inglês (`en`) e coreano (`ko`).
- **Idioma em estudo**: idioma suportado que o usuário adicionou ao próprio perfil.
- **Idioma ativo**: o idioma em estudo selecionado no momento. Há sempre exatamente um.
- **Base comum do enriquecimento**: campos que todo idioma tem (seção 5.1).
- **Campos específicos**: campos que só existem em um idioma (seções 5.2 e 5.3).
- **Forma usada na frase**: o trecho exato da frase de exemplo em que o termo aparece, já flexionado ou conjugado (ex.: `먹었어요` numa frase com o termo `먹다`).

## 2. Atores

| Ator | Papel |
|---|---|
| Usuário autenticado | Adiciona idiomas ao perfil, troca o idioma ativo e usa todas as funcionalidades existentes dentro do idioma ativo. Só enxerga os próprios dados. |
| Sistema | Separa os dados por idioma, escolhe prompt, voz e campos de acordo com o idioma do termo e migra os dados existentes para o inglês. |
| Serviço de IA (externo) | Enriquece termos e avalia frases em qualquer idioma suportado ([ADR 0015](../adr/0015-llm-provider-gemini.md)). |
| Serviço de TTS (externo) | Gera áudio com a voz do idioma do texto ([ADR 0017](../adr/0017-tts-google-cloud-chirp3.md)). |

## 3. Requisitos Funcionais

### Idiomas do perfil

**RF-001 — Seletor de idioma.** O topo do app, em todas as telas autenticadas, mostra o idioma ativo com sua bandeira e seu nome. Ao tocar, abre a lista dos idiomas em estudo. Cada item mostra bandeira, nome e o número de cartões que vencem hoje naquele idioma (RN-011). Escolher um item torna esse idioma o ativo (RF-003).

**RF-002 — Adicionar idioma.** A lista do seletor termina com "Estudar outro idioma", que mostra os idiomas suportados que ainda não estão no perfil. Ao escolher um, o usuário informa o nível CEFR nesse idioma (padrão `A1`). O idioma entra no perfil com as configurações padrão (RN-004) e se torna o ativo. Se todos os idiomas suportados já estão no perfil, a opção não aparece.

**RF-003 — Trocar o idioma ativo.** Trocar o idioma ativo vale na hora e em todos os aparelhos do usuário: a escolha fica guardada no servidor. A tela atual é recarregada com os dados do novo idioma. Se a tela atual mostra um item de outro idioma (ex.: detalhe de um termo em inglês e o usuário troca para coreano), o app volta para a lista de termos.

**RF-004 — Bandeiras.** Cada idioma suportado tem uma bandeira, exibida como imagem vetorial (não emoji, que não aparece como bandeira no Windows): inglês com a bandeira dos EUA (variante americana da voz e da pronúncia) e coreano com a da Coreia do Sul.

### Dados separados por idioma

**RF-005 — Recorte pelo idioma ativo.** Todas as telas e contadores mostram apenas dados do idioma ativo: lista de termos, busca, filtros, detalhe, propostas de fusão, sessão de revisão e seus contadores, prática de frases (sorteio e histórico) e a tela inicial.

**RF-006 — Captura no idioma ativo.** Todo termo capturado (individual ou em lote) pertence ao idioma ativo no momento da captura. Os fluxos de captura não mudam.

**RF-007 — Configurações por idioma.** A tela de configurações ganha uma seção do idioma ativo, com o nome do idioma no título, contendo: nível CEFR, novos cartões por dia e revisões por dia. As demais configurações continuam globais (RN-003).

### Enriquecimento por idioma

**RF-008 — Enriquecimento no idioma do termo.** O enriquecimento de um termo usa as instruções, os campos específicos e o nível CEFR do idioma do termo, não do idioma ativo no momento do processamento.

**RF-009 — Definição exibida conforme o nível.** Cada sentido tem duas definições: em pt-BR e no idioma estudado (seção 5.1). O detalhe do termo e o verso do cartão mostram a definição em pt-BR quando o nível atual do usuário naquele idioma é `A1` ou `A2`, e a definição no idioma estudado do `B1` em diante (RN-007).

**RF-010 — Campos específicos na tela.** O detalhe do termo e o verso do cartão mostram os campos específicos do idioma do termo (seções 5.2 e 5.3), no lugar onde hoje aparece o IPA e as formas flexionadas. Rótulos dependem do idioma (ex.: "Pronúncia (IPA)" no inglês, "Romanização" no coreano). No coreano, o verso mostra as formas do presente nos três níveis numa linha; o detalhe mostra a tabela com presente e passado (seção 12).

**RF-011 — Romanização só no verso.** No coreano, a romanização aparece no verso do cartão e no detalhe do termo, nunca na frente do cartão.

**RF-012 — Edição por idioma.** A edição do enriquecimento (RF-007 da E2) passa a cobrir as duas definições de cada sentido e o campo de pronúncia do idioma (IPA no inglês, romanização no coreano), com os limites das seções 5.1 a 5.3.

**RF-013 — Termo de outro idioma.** Se a IA indicar que o texto não é um termo do idioma do termo, o termo vai para `unrecognized`, como na RF-012 da E2. A mensagem cita o idioma: "Não reconhecemos *X* como um termo em coreano. Se ele for de outro idioma, troque o idioma ativo e capture de novo; depois exclua este termo.".

### Áudio e prática

**RF-014 — Voz por idioma.** Todo áudio (termo, frases de exemplo, frases de contexto, frases próprias e versão sugerida da prática) usa a voz do idioma do termo ou da rodada. A voz de cada idioma é fixa e definida pelo operador.

**RF-015 — Prática no idioma ativo.** A prática de frases (E5) sorteia termos do idioma ativo, pede que o usuário escreva no idioma ativo e avalia o texto com instruções desse idioma. O feedback continua em pt-BR. Cada rodada pertence ao idioma ativo no momento em que foi criada.

### Migração e isolamento

**RF-016 — Migração dos dados existentes.** Ao entrar em produção, todo usuário existente passa a ter o inglês como único idioma em estudo e como idioma ativo. Todos os termos, cartões, registros de revisão, rodadas de prática e áudios existentes passam a pertencer ao inglês, sem perda de histórico. O nível CEFR e os limites diários atuais viram as configurações do inglês.

**RF-017 — Isolamento entre usuários conferido.** Como o app passa a ter mais de um usuário real, a entrega inclui a verificação de que toda leitura e escrita considera apenas os dados do usuário autenticado (RN-012 da E1), com teste automatizado para cada rota que recebe identificador de termo, cartão, rodada ou áudio.

## 4. Regras de Negócio

**RN-001 — Idioma do termo é fixo.** Um termo pertence a um único idioma, definido na captura, e não muda de idioma. Para "mover" um termo, o usuário o exclui e o captura de novo no outro idioma.

**RN-002 — Unicidade por idioma.** O texto normalizado de um termo é único por usuário **e idioma**. O mesmo texto pode existir em dois idiomas como termos diferentes. Propostas de fusão (RF-009 da E2) só envolvem termos do mesmo idioma.

**RN-003 — Configurações por idioma e globais.**
- Por idioma: nível CEFR, novos cartões por dia, revisões por dia.
- Globais: interesses, limite diário de custo de IA, retenção desejada, limiar de dominado, limiar de problemático, autoplay do termo e da frase.

Os limites diários de novos cartões e de revisões contam apenas os cartões do idioma correspondente. O limite diário de custo de IA (RN-014 da E2) é um só para todos os idiomas, e a franquia mensal de TTS (E4) também.

**RN-004 — Padrões de um idioma novo.** Ao adicionar um idioma: nível escolhido pelo usuário (padrão `A1`), 10 novos cartões por dia e 100 revisões por dia (os padrões da E3).

**RN-005 — Sempre um idioma ativo.** Todo usuário tem ao menos um idioma em estudo e exatamente um idioma ativo. Usuário criado pela CLI começa com o inglês como idioma em estudo e ativo. Não é possível remover um idioma do perfil.

**RN-006 — Normalização Unicode.** Antes das regras de normalização da E1 (RN-001 da E1), todo texto de termo, ocorrência, frase própria e texto da prática é convertido para a forma Unicode NFC. Assim, uma sílaba coreana digitada pronta (`사`) ou em partes (`ᄉ` + `ᅡ`) vira o mesmo texto, e o mesmo vale para acentos em outros idiomas.

**RN-007 — Escolha da definição exibida.** A definição exibida segue o nível **atual** do usuário no idioma do termo, não o nível do dia em que o termo foi enriquecido. Mudar o nível troca a definição exibida de todos os termos daquele idioma na hora, sem reprocessar. Se a definição escolhida não existir (termos enriquecidos antes desta funcionalidade só têm a definição no idioma estudado), a tela mostra a outra. O restante do conteúdo (vocabulário das definições, frases de exemplo) continua como foi gerado; mudar o nível não reprocessa termos (RN-015 da E2).

**RN-008 — Forma usada em cada frase de exemplo.** Cada frase de exemplo gerada pela IA informa a forma do termo usada nela (seção 5.1). A validação exige que essa forma apareça literalmente na frase. Essa regra substitui, para todos os idiomas, a exigência de que a frase contenha o termo ou uma das formas flexionadas listadas (validação da E2), que não funciona para idiomas com muitas terminações, como o coreano. A marcação do termo na frase (frente do cartão, RF-005 da E3) usa essa forma quando ela existe; nas frases geradas antes desta funcionalidade, a marcação continua como hoje.

**RN-009 — Coreano: forma canônica.** A forma canônica de um termo coreano é a forma de dicionário: verbos e adjetivos terminados em `-다` (`먹었어요` → `먹다`), substantivos sem partícula (`학교에` → `학교`). Expressões fixas mantêm a forma em que costumam ser usadas.

**RN-010 — Coreano: frases de exemplo.** As frases de exemplo em coreano usam o estilo polido do dia a dia (해요체), salvo quando o termo só existe em outro nível de fala; nesse caso, a frase usa o nível próprio do termo e o registro o indica (seção 5.3).

**RN-011 — Contador do seletor.** O número ao lado de cada idioma no seletor é a quantidade de cartões daquele idioma que a sessão de revisão de hoje apresentaria (vencidos e novos dentro dos limites do idioma). Idioma sem cartões pendentes não mostra número.

**RN-012 — Resposta no sistema de escrita do idioma.** Na prática de frases, o texto é avaliado no sistema de escrita do idioma (Hangul no coreano). Texto romanizado não é aceito como resposta válida: a IA o avalia como texto que não usa os termos e explica no feedback que a resposta deve ser escrita em Hangul.

**RN-013 — Idioma novo por configuração.** Um idioma suportado é definido por: código, nome em pt-BR, bandeira, instruções de enriquecimento, instruções de avaliação de frases, voz de TTS e campos específicos. Incluir um idioma não exige mudança nas telas além dos rótulos e da exibição dos campos específicos do novo idioma.

## 5. Dados de Entrada

### 5.1 Enriquecimento: base comum (resposta da IA, após validação)

Mudanças em relação à seção 5.1 da E2, válidas para todos os idiomas:

| Campo | Mudança |
|---|---|
| Reconhecido | Falso também quando o texto não pertence ao idioma do termo (RF-013) |
| Sentidos | Cada sentido passa a ter **definição em pt-BR** (até 300 caracteres) e **definição no idioma estudado** (até 300 caracteres), em linguagem simples para o nível do usuário, além da classe gramatical e da tradução de apoio em pt-BR, que continuam |
| Frases de exemplo | Cada frase passa a ter a **forma usada** (até 100 caracteres), que deve aparecer literalmente no texto da frase (RN-008). O texto da frase é no idioma do termo |
| Confusões comuns | Inclui falsos cognatos com o português apenas quando eles existem no idioma; no coreano, prioriza palavras parecidas na escrita, no som ou no sentido |
| Tipo do termo, registro, nível CEFR, frequência, colocações, sinônimos, antônimos, sentido de cada ocorrência | Sem mudança na base comum; o registro ganha valores no coreano (5.3) |
| IPA e formas flexionadas | Deixam a base comum e passam a ser campos específicos do inglês (5.2) |

### 5.2 Campos específicos do inglês

Sem mudança de conteúdo em relação à E2:

| Campo | Validações |
|---|---|
| IPA | Transcrição na variante americana; até 200 caracteres |
| Formas flexionadas | Lista; RN-004 da E2 |

### 5.3 Campos específicos do coreano

| Campo | Tipo | Obrigatório | Validações |
|---|---|---|---|
| Romanização | texto | Sim | Romanização revisada do coreano; até 200 caracteres |
| Formas por nível de fala | objeto | Sim para verbos e adjetivos (presente e passado); opcional para expressões que mudam com o nível (só presente); ausente nos demais | Informal (`먹어` / `먹었어`), polido (`먹어요` / `먹었어요`) e formal (`먹습니다` / `먹었습니다`); numa expressão, os equivalentes de cada nível (`고마워` / `고마워요` / `감사합니다`), um deles igual ao termo; até 50 caracteres cada. Substitui as "conjugações" (seção 12) |
| Nível de fala | enum | Não | Preenchido só quando o termo é próprio de um nível: `informal_banmal` (반말), `polite` (존댓말), `honorific` (honorífico). Termo neutro fica sem valor |

O tipo do termo no coreano usa os mesmos valores da E2; `phrasal_verb` não se aplica e não deve ser devolvido.

### 5.4 Idioma em estudo (RF-002)

| Campo | Obrigatório | Padrão | Validações |
|---|---|---|---|
| Idioma | Sim | — | Um idioma suportado que ainda não está no perfil |
| Nível CEFR | Sim | `A1` | `A1` a `C2` |

### 5.5 Configurações por idioma (RF-007)

Os campos de nível (RF-017 da E2) e de novos/revisões por dia (seção 5.4 da E3) mudam de lugar, com os mesmos limites e mensagens. O rótulo "Nível de inglês" passa a ser "Nível em *idioma*".

## 6. Estados e Transições

### 6.1 Idiomas do perfil

| Estado do idioma suportado | Ação | Resultado |
|---|---|---|
| Fora do perfil | Adicionar (RF-002) | Em estudo e ativo |
| Em estudo, não ativo | Escolher no seletor (RF-003) | Ativo; o anterior fica em estudo |
| Ativo | Escolher outro no seletor | Em estudo |
| Em estudo | Remover | Não existe nesta funcionalidade |

Os estados do termo (E2), do cartão (E3), do áudio (E4) e da rodada (E5) não mudam; apenas passam a existir separadamente em cada idioma.

## 7. Edge Cases e Tratamento de Erros

| Cenário | Comportamento esperado | Mensagem ao usuário |
|---|---|---|
| Termo em inglês capturado com o coreano ativo | Termo vai para `unrecognized` no coreano (RF-013) | "Não reconhecemos *X* como um termo em coreano. Se ele for de outro idioma, troque o idioma ativo e capture de novo; depois exclua este termo." |
| Mesmo texto capturado em dois idiomas (ex.: `ok`) | Dois termos independentes (RN-002) | — |
| Idioma trocado em outro aparelho enquanto uma tela está aberta | A tela aberta continua no idioma em que foi carregada até a próxima navegação ou recarga; ações gravadas usam o idioma do item em questão (ex.: a nota de revisão vale para o cartão revisado), não o idioma ativo | — |
| Captura enviada logo depois de trocar de idioma em outro aparelho | O termo vai para o idioma ativo no servidor no momento da captura; a resposta mostra em qual idioma o termo foi salvo | "Salvo em Coreano." (só quando o idioma difere do exibido na tela) |
| Sessão de revisão aberta e troca de idioma | A sessão atual é descartada e a do novo idioma é montada; as notas já dadas continuam gravadas | — |
| Rodada de prática em andamento e troca de idioma | O texto não enviado é descartado; rodadas já enviadas ficam no histórico do idioma delas | — |
| Termo antigo sem definição em pt-BR e usuário em `A1`/`A2` | Mostra a definição no idioma estudado (RN-007) | — |
| Frase de exemplo cuja forma usada não aparece no texto | Resposta inválida; segue a correção e a falha da RN-008 da E2 | — |
| Teclado coreano com sílaba ainda em composição ao enviar um formulário | O envio considera o texto completo, incluindo a última sílaba; Enter durante a composição não envia o formulário | — |
| Sílaba digitada em partes (jamo) e depois pronta | Mesmo texto normalizado (RN-006); a captura acusa termo existente | Mensagens da E1 |
| Prática com texto romanizado no coreano | Avaliação normal com feedback pedindo Hangul (RN-012) | Feedback da IA |
| Idioma ativo sem cartões | Telas vazias com os textos atuais; o seletor não mostra contador | Textos atuais da E3 e da E5 |
| Voz do coreano não configurada no servidor | Áudios do coreano ficam com falha, como na E4; o restante funciona | Estados de falha da E4 |

## 8. Fora do Escopo

- Importador específico do Google Tradutor, de planilhas ou de outros apps (a captura em lote atual atende).
- Detecção automática do idioma do termo na captura (ideia I-07).
- Remover um idioma do perfil.
- Idioma nativo configurável (continua pt-BR).
- Ensino do alfabeto Hangul.
- Hanja (caracteres chineses de origem das palavras coreanas).
- Romanização na frente do cartão.
- Romanização aceita como resposta na prática.
- Escala TOPIK (todos os idiomas usam CEFR).
- Partículas coreanas como campo do enriquecimento (aparecem nas frases).
- Reprocessar termos existentes para gerar a definição em pt-BR.
- Idiomas além do inglês e do coreano.

## 9. Premissas e Dependências

- A usuária do coreano lê Hangul em nível iniciante e digita com o teclado coreano do celular.
- O modelo de IA em uso ([ADR 0015](../adr/0015-llm-provider-gemini.md)) gera conteúdo em coreano com qualidade suficiente; isso é validado antes de fechar as instruções (critério 2 da seção 10).
- O provedor de TTS ([ADR 0017](../adr/0017-tts-google-cloud-chirp3.md)) tem voz natural em coreano coberta pela mesma franquia mensal; a confirmação e a escolha da voz, ouvindo amostras, ficam no blueprint.
- As funcionalidades futuras (lacuna, múltipla escolha, pronúncia, palavras frequentes) consideram o idioma do termo; isso é registrado no overview, sem implementação agora.
- A mudança de visão do projeto (de "aprender inglês" para "aprender idiomas, inglês primeiro") é registrada no overview e num ADR.

## 10. Critérios de Aceite

1. Usuário existente continua vendo todos os seus termos, cartões, revisões e rodadas, agora no inglês, sem perda de histórico (RF-016).
2. Antes de fechar as instruções do coreano, o enriquecimento de 5 a 10 palavras que a usuária do coreano já estudou é gerado e avaliado por ela; os ajustes pedidos entram nas instruções.
3. A usuária adiciona o coreano, captura termos, recebe enriquecimento com romanização, conjugações e definição em pt-BR, ouve o áudio com voz coreana, revisa cartões e pratica frases em Hangul.
4. Trocar o idioma no celular reflete no desktop, e cada idioma mostra só os próprios termos, cartões, rodadas e contadores.
5. Limites de novos cartões e revisões de um idioma não afetam o outro.
6. Mudar o nível de `A2` para `B1` troca na hora a definição exibida dos termos daquele idioma.
7. Todos os campos de texto funcionam com o teclado coreano no celular Android (Gboard ou teclado Samsung, no Chrome e na PWA): composição de sílabas, envio, contadores.
8. Nenhuma rota devolve ou altera dados de outro usuário (RF-017).
9. A usuária do coreano usa o app por alguns dias e dá feedback; os pontos levantados são registrados e, quando couberem no escopo, corrigidos antes de encerrar a entrega.

## 11. Questões em Aberto

Questões técnicas, resolvidas no blueprint (§1.2):

- ~~Voz coreana do TTS e confirmação da franquia~~: `ko-KR-Chirp3-HD-Achernar`, escolhida ouvindo amostras; a franquia de 1M de caracteres por mês é da SKU do Chirp 3 HD, compartilhada entre idiomas.
- ~~Fonte das bandeiras vetoriais~~: biblioteca `country-flag-icons` (MIT), import por bandeira.
- ~~Campos específicos e migração do IPA e das flexões~~: chaves por idioma no payload JSONB; o IPA e as flexões existentes já são as chaves do inglês e não precisaram de migração.
- ~~Envio de formulários durante a composição (IME)~~: o Enter é ignorado enquanto `isComposing` ou `keyCode === 229` (o Chrome do Android manda 229 durante a composição; o Safari manda o Enter da confirmação com `isComposing` falso); a validação no Android fica para a produção (critério 7).

## 12. Feedback da produção (critério 9)

Registrado em 2026-12-15, depois de alguns termos coreanos capturados pela usuária.

**Traduções para o pt-BR pouco naturais ou erradas.** Exemplos:

| Frase | Tradução gerada | Problema |
|---|---|---|
| 가족은 저에게 가장 소중한 사람이에요. | "A minha família é a pessoa mais preciosa para mim." | Palavra por palavra, com artigo antes do possessivo (soa português de Portugal) |
| 동생이 선물을 받아서 질투를 해요. | "O meu irmão mais novo está com ciúmes porque ganhou um presente." | **Sentido errado**: o sujeito omitido de 질투를 해요 é quem fala, não quem ganhou o presente; e 동생 não tem gênero |
| 질투 | "ciúme" | Incompleta: 질투 cobre ciúme e inveja |

Decisões:

- As instruções da IA passam a pedir pt-BR idiomático (traduzir o sentido, não a estrutura), todos os equivalentes comuns na tradução do sentido (`ciúme, inveja`), frases de exemplo em que fique claro quem faz o quê (no coreano, sujeito explícito quando a omissão deixaria a frase ambígua) com a tradução mantendo os mesmos papéis, e sem gênero inventado para palavras neutras (동생). As regras de português valem para os dois idiomas.
- Termos coreanos já enriquecidos são reprocessados em lote depois do deploy, só os do coreano e sem edições manuais (mantém cartão e histórico). Os editados, se houver, ficam com o reprocessamento manual que já existe, que sobrescreve as edições após confirmação. Sem migração.

**Variações por nível de fala.** As "conjugações" (dicionário, presente polido, passado polido, formal) viram **formas por nível de fala** (seção 5.3): informal, polido e formal, no presente e no passado, para verbos e adjetivos; e, para expressões que mudam com o nível (agradecimentos, desculpas, cumprimentos), os equivalentes de cada nível, só no presente. Substantivos e expressões que não variam ficam sem o campo.

- **Verso do cartão**: uma linha com o presente nos três níveis, com rótulo (ex.: informal 소중해 · polido 소중해요 · formal 소중합니다). Revê a decisão do blueprint de deixar as conjugações só no detalhe: quem não lembrou a palavra tende a querer ver as outras formas.
- **Detalhe do termo**: tabela informal / polido / formal × presente / passado.
- Termos coreanos enriquecidos antes da mudança não mostram as formas até serem reprocessados.
