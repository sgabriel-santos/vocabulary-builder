# Ideias

Caderno de ideias que surgiram durante o desenvolvimento e que **ainda não fazem parte do escopo**. Elas ficam aqui para não se perderem e para serem retomadas e aprofundadas mais tarde.

- Cada ideia recebe um código `I-xx`, que não se confunde com as funcionalidades `F-xx` do [`project-overview.md`](project-overview.md).
- Uma ideia **não autoriza implementação**. Para entrar no escopo, ela precisa ser discutida, virar uma funcionalidade `F-xx` no overview e ser posicionada no roadmap ou no [plano de entregas](delivery-plan.md).
- Quando uma ideia for promovida ou descartada, atualize o status e registre o motivo.

| Código | Ideia | Status |
|---|---|---|
| [I-01](#i-01--feed-dos-canais-de-inglês-do-youtube) | Feed dos canais de inglês do YouTube | Em incubação (ciclo 2) |
| [I-02](#i-02--frases-completas-capturadas-como-termo) | Frases completas capturadas como termo | Em incubação |
| [I-03](#i-03--cartão-por-sentido) | Cartão por sentido | Em incubação (aguarda validação com o uso da E3) |
| [I-04](#i-04--página-do-vídeo) | Página do vídeo | Em incubação |
| [I-05](#i-05--outros-idiomas-além-do-inglês) | Outros idiomas além do inglês | Em incubação |
| [I-06](#i-06--troca-da-voz-do-áudio) | Troca da voz do áudio | Em incubação |
| [I-07](#i-07--detecção-do-idioma-na-captura) | Detecção do idioma na captura | Em incubação |
| [I-08](#i-08--treino-livre-de-exercícios) | Treino livre de exercícios | Em incubação |
| [I-09](#i-09--mascote) | Mascote | Em incubação |
| [I-10](#i-10--fala-gravada-em-vídeo-com-feedback) | Fala gravada em vídeo com feedback | Em incubação (ciclo 2) |
| [I-11](#i-11--captura-escrevendo-em-português) | Captura escrevendo em português | Promovida: F-24 (ciclo 1) |
| [I-12](#i-12--adicionar-termo-a-partir-da-frase-na-revisão) | Adicionar termo a partir da frase na revisão | Em incubação |
| [I-13](#i-13--cadastro-com-o-google-e-recuperação-de-senha) | Cadastro com o Google e recuperação de senha | Promovida: F-22 (ciclo 1) |
| [I-14](#i-14--descoberta-de-palavras-frequentes) | Descoberta de palavras frequentes | Em incubação (antiga E6) |
| [I-15](#i-15--conversação-com-a-ia) | Conversação com a IA | Em incubação (ciclo 2) |
| [I-16](#i-16--monitoramento-de-uso-e-custo) | Monitoramento de uso e custo | Em incubação (importante a partir do beta) |
| [I-17](#i-17--lembretes-por-notificação-no-celular) | Lembretes por notificação no celular | Promovida: F-25 (ciclo 1) |
| [I-18](#i-18--compartilhar-resultados-nas-redes-sociais) | Compartilhar resultados nas redes sociais | Em incubação (a discutir em 2026-12-26) |
| [I-19](#i-19--página-de-apresentação-landing-page) | Página de apresentação (landing page) | Em incubação |
| [I-20](#i-20--convidar-a-instalar-o-app) | Convidar a instalar o app | A fazer antes do primeiro convite |
| [I-21](#i-21--deploy-por-release) | Deploy por release | Em incubação |
| [I-22](#i-22--minhas-frases-do-dia-a-dia) | Minhas frases do dia a dia | Em incubação (ciclo 2, depois do YouTube) |
| [I-23](#i-23--diário-com-apoio-do-português) | Diário com apoio do português | Em incubação (para o FRD da F-18, ciclo 2) |

---

## I-01 — Feed dos canais de inglês do YouTube

**Registrada em:** 2026-12-03 · **Status:** em incubação

### Ideia

Uma seção do app que mostra os vídeos recentes dos canais de estudo de inglês que o usuário acompanha. Os vídeos são assistidos dentro do próprio app.

### Motivação

- Ao abrir o YouTube para estudar, o usuário recebe muitas recomendações que não têm a ver com inglês e perde o foco no que pretendia estudar.
- Uma lista que mostra só os canais escolhidos, em ordem cronológica e sem recomendações, tira essa distração.

### Por que combina com o app

- **Captura com contexto:** com o vídeo tocando dentro do app, a captura (F-01) pode vir com `source_url` e `source_timestamp` preenchidos pelo player (princípio 1 do overview). Uma conta do YouTube dedicada só a canais de inglês resolveria a distração, mas não daria esse ganho.
- **Vídeo de origem (F-05):** reaproveita o mesmo player para abrir o vídeo no minuto em que o termo apareceu.
- **Estúdio de vídeo (F-17):** o feed pode virar a porta de entrada para "praticar este vídeo no estúdio".

### Primeiras notas técnicas (a validar)

- **Lista de vídeos:** cada canal tem um feed RSS público (`https://www.youtube.com/feeds/videos.xml?channel_id=<id>`), sem chave nem cota, mas com só os ~15 vídeos mais recentes. Para o histórico completo, a alternativa é a YouTube Data API v3 (cota gratuita diária).
- **Reprodução:** YouTube IFrame Player API, a mesma prevista no F-17.1 e dentro dos termos de uso. A ideia só lista e reproduz vídeos, então **não depende** da questão em aberto 13 (transcrição de vídeos de terceiros).
- **Backend:** um port para a fonte do feed (com fake nos testes) e uma atualização periódica no worker que já existe.

### Limitações conhecidas

- O player embutido ainda mostra cards e telas finais, e o logo leva ao youtube.com. Com `rel=0`, as sugestões finais ficam restritas ao mesmo canal, mas não somem.
- No iOS (PWA), a reprodução inline exige `playsinline` e não toca em segundo plano.

### Para discutir ao retomar

- O feed é a tela inicial ou uma aba própria?
- Estado por vídeo: assistido, ignorado, salvo para depois?
- Filtrar Shorts e/ou vídeos por duração?
- Como cadastrar canais: colar a URL do canal ou importar as inscrições?
- Em qual entrega ou fase entra, e qual a relação com o F-17?

---

## I-02 — Frases completas capturadas como termo

**Registrada em:** 2026-12-05 · **Status:** em incubação

### Ideia

Definir o que o app faz quando o usuário captura uma frase inteira (ex.: *Can I get a bottle of water to go?*) no lugar de uma palavra ou expressão.

### Motivação

- Na validação da E2 em produção, essa frase terminou como `unrecognized`. Pelo FRD da E2 o comportamento está correto: o prompt só prevê palavras, phrasal verbs, idioms, colocações, gírias e siglas, e a IA não reconheceu a frase como um termo.
- A mensagem "Não reconhecemos … como um termo em inglês" engana: a frase é inglês válido. A expressão que interessa ali é provavelmente *to go* ("para viagem"), e a frase seria o contexto dela.

### Caminhos possíveis (a discutir)

- **a) Sugerir o termo:** a IA detecta a frase completa e propõe a expressão a estudar, com a frase como contexto (ex.: termo *to go*, ocorrência com a frase). O usuário confirma ou escolhe outra expressão.
- **b) Aceitar frases prontas:** frases úteis (*chunks*, como *Can I get … to go?*) viram um tipo de termo, com enriquecimento próprio (sem lema nem formas flexionadas).
- Em qualquer caminho, a mensagem de `unrecognized` deve diferenciar "texto sem sentido" de "frase completa".

### Para discutir ao retomar

- Qual caminho combina melhor com a repetição espaçada (F-06) e com o diário (F-18)?
- A captura em lote também deve separar frase e termo?
- Entra junto com a repaginação ou numa entrega própria?

---

## I-03 — Cartão por sentido

**Registrada em:** 2026-12-05 · **Status:** em incubação, **aguarda validação com o uso da E3**

### Ideia

No detalhe do termo (ou no verso do cartão), a ação "estudar também este sentido" cria um cartão próprio para um sentido que o usuário quer aprender, além do cartão de significado do termo.

### Motivação

- Na E3, cada termo tem um único cartão de significado, avaliado pelo sentido da frase mostrada na frente (normalmente o sentido em que o usuário encontrou o termo). Os outros sentidos aparecem no verso, mas não são cobrados.
- Termos com sentidos muito diferentes (ex.: `run` = correr / administrar) podem merecer prática separada.

### Antes de discutir

**Esta ideia precisa passar primeiro por validação.** Só depois de usar os cartões da E3 por algum tempo o usuário saberá se sente falta de praticar os outros sentidos ou se a exposição no verso basta. Sem essa evidência, a ideia não deve ser aprofundada.

### Para discutir ao retomar

- O cartão por sentido convive com o cartão do termo ou o substitui?
- Como a frente escolhe frases desse sentido (frases da IA ligadas ao sentido, desde a E3)?
- Como o estado de domínio do termo combina os estados dos vários cartões?

---

## I-04 — Página do vídeo

**Registrada em:** 2026-12-06 · **Status:** em incubação

### Ideia

O vídeo de onde os termos vieram ganha uma página própria no app: o player do vídeo e, ao lado, a lista dos termos capturados nele, com os minutos em que aparecem. A navegação vale nos dois sentidos:

- **Do vídeo para os termos:** ao abrir a página, o usuário vê tudo o que já capturou naquele vídeo. Clicar num termo leva o player ao minuto em que ele aparece (quando houver timestamp).
- **Do termo para o vídeo:** o link de origem no detalhe do termo abre a página do vídeo no app, e não o youtube.com, com o vídeo no minuto da ocorrência e os outros termos do mesmo vídeo.

### Motivação

- Hoje todos os termos do usuário vêm de vídeos de canais de inglês, e é comum capturar vários termos de um mesmo vídeo.
- Rever o vídeo junto com os termos capturados nele reforça o contexto (princípio 1 do overview) e evita capturar de novo o que já foi capturado.

### Relação com o que já existe

- **F-05 (vídeo de origem):** já prevê abrir o vídeo no minuto da ocorrência. A página do vídeo é o lugar natural para isso.
- **F-13 (agrupamento por fonte):** prevê "palavras do vídeo X" como filtro da lista. A página do vídeo vai além, porque junta o player e os termos.
- **[I-01](#i-01--feed-dos-canais-de-inglês-do-youtube):** o feed dos canais vira a porta de entrada para a mesma página, que já mostraria o que foi capturado em cada vídeo. A página **não depende** do feed: funciona com qualquer link colado na captura ou na importação em lote.
- **Captura com link:** a captura individual já aceita link e minuto, e a importação em lote passou a aceitar um link de origem comum ao lote (sem minuto). Cada termo capturado com link hoje já entra agrupado quando a página existir.

### Primeiras notas técnicas (a validar)

- **Identidade do vídeo:** o mesmo vídeo chega com URLs diferentes (`youtu.be/ID`, `youtube.com/watch?v=ID&t=…`, `youtube.com/shorts/ID`, parâmetros como `si` e `list`). Agrupar comparando a URL como texto não funciona. É preciso extrair o ID do vídeo, seja numa entidade `Video` (com título e canal, compartilhada com o I-01 e o F-17), seja num `video_id` derivado na ocorrência. É uma decisão de domínio a tomar ao retomar.
- **Reprodução:** YouTube IFrame Player API (a mesma do I-01 e do F-17.1), com `seekTo` para ir ao minuto do termo.
- **Links que não são do YouTube** (artigos, podcasts) continuam como link externo, sem página própria.

### Para discutir ao retomar

- Entidade `Video` ou `video_id` derivado? Buscar título e canal do vídeo (oEmbed) para a página e para a lista de fontes?
- Na página do vídeo, a captura vem com link e minuto preenchidos pelo player?
- A página mostra o estado de cada termo (novo, aprendendo, dominado) e permite revisar só os termos daquele vídeo?
- Em qual entrega entra: junto com o F-05 ou com o F-13, ou junto com o I-01?

---

## I-05 — Outros idiomas além do inglês

**Registrada em:** 2026-12-06 · **Status:** em incubação

### Ideia

Ampliar o app para estudar outros idiomas, e não só o inglês. Os idiomas que vão entrar ainda serão decididos.

### Motivação

- O fluxo do app (capturar, enriquecer com IA, revisar com FSRS, praticar pronúncia) serve para qualquer idioma.
- O usuário pretende estudar outros idiomas além do inglês.

### O que hoje pressupõe o inglês (a revisar ao retomar)

- **Domínio:** o termo não tem idioma. A deduplicação (`normalized_text` único por usuário) teria de passar a considerar o idioma, já que a mesma grafia pode existir em dois idiomas.
- **Enriquecimento (F-02):** o prompt, os tipos de termo (`phrasal_verb`, por exemplo), a IPA na variante americana e os níveis CEFR foram pensados para o inglês.
- **Escritas não latinas** (ex.: coreano, japonês): exigiriam romanização ao lado do texto e talvez outras regras de normalização e de marcação do termo na frase.
- **Ferramentas por idioma:** lematização com spaCy (um modelo por idioma), listas de frequência (F-16), TTS (F-11) e avaliação de pronúncia (F-09) dependem do suporte de cada provedor ao idioma.
- **Revisão:** sessão e limites diários separados por idioma ou compartilhados?
- **Interface:** continua em pt-BR. O que muda é o idioma do conteúdo estudado.

### Para discutir ao retomar

- Quais idiomas entram, e em que ordem?
- O idioma fica no termo, num "baralho" por idioma ou nas configurações do usuário?
- Em que entrega entra? Quanto mais tarde, mais funcionalidades presas ao inglês teriam de ser adaptadas. Vale ao menos registrar o idioma no termo antes disso?

---

## I-06 — Troca da voz do áudio

**Registrada em:** 2026-12-07 · **Status:** em incubação

### Ideia

Permitir trocar a voz do áudio dos termos e das frases (F-11) sem perder os áudios existentes durante a troca, e talvez deixar o usuário escolher a voz.

### Motivação

- Na E4, a voz é única e fixa (`en-US-Chirp3-HD-Achird`, RN-003). Ela vem da variável de ambiente `TTS_VOICE`, que só o operador muda; o usuário não escolhe e não há opção na interface.
- Trocar a variável hoje funciona, mas de forma bruta: a reconciliação do worker remove na hora todos os áudios da voz antiga e enfileira tudo de novo com a voz nova. Até a fila andar, os textos ficam em "Áudio sendo gerado".

### Custo de regerar tudo (medido em 2026-12-07)

- ~176 caracteres por termo enriquecido (texto do termo, frases da IA, frases de contexto e frases próprias).
- 1.000 termos ≈ 176 mil caracteres ≈ 20% da franquia mensal do Chirp 3 HD (1M de caracteres; o app considera 900 mil).
- Com a trava mensal ligada (`TTS_STOP_AT_FREE_TIER=true`, padrão), o custo continua zero: passando da franquia, a geração espera o mês seguinte. Sem a trava, acima da franquia: US$ 30/1M de caracteres.
- O risco real é o tempo sem áudio, não o dinheiro: uma base grande com a franquia do mês já consumida ficaria sem áudio até o mês seguinte.

### Caminhos possíveis (a discutir)

1. **Regerar tudo** (comportamento atual ao mudar a voz de um idioma, `TTS_VOICE_EN` ou `TTS_VOICE_KO` desde a F-21).
2. **Voz nova só para textos novos**: os áudios existentes ficam com a voz antiga (vozes misturadas). Exige tirar a voz da identidade do áudio (RN-002).
3. **Manter o áudio antigo até o novo ficar pronto**: a consulta do áudio cai para a voz anterior enquanto a nova não está `ready`, e a limpeza só remove o antigo depois disso.

A coluna `audio_clips.voice` já registra a voz de cada arquivo, o que permite qualquer um dos caminhos sem perder dados.

### Para discutir ao retomar

- A troca é do operador (variável de ambiente) ou vira uma configuração do usuário?
- Vale oferecer amostras das vozes nas configurações?
- Qual caminho, e com que ritmo de regeração (franquia mensal, limite diário)?

---

## I-07 — Detecção do idioma na captura

**Registrada em:** 2026-12-10 · **Status:** em incubação

### Ideia

Ao capturar um termo, detectar se ele pertence a outro idioma em estudo e sugerir salvá-lo nesse idioma, em vez de deixá-lo como "não reconhecido" no idioma ativo.

### Motivação

- Com a F-21 (vários idiomas), o termo vai sempre para o idioma ativo. Quem esquece de trocar o seletor pode salvar uma palavra no idioma errado; hoje a IA só a marca como não reconhecida (RF-013 do [FRD da F-21](multi-language/frd-multi-language.md)).

### Para discutir ao retomar

- A detecção é local (pelo sistema de escrita, ex.: Hangul) ou feita pela IA no enriquecimento?
- O app move o termo sozinho ou só sugere?

## I-08 — Treino livre de exercícios

**Registrada em:** 2026-12-15 · **Status:** em incubação

### Ideia

Na aba "Praticar", oferecer os exercícios da escada da revisão (múltipla escolha, escuta e lacuna) como treino livre: o usuário escolhe o exercício e pratica termos sorteados quando quiser, além da revisão do dia.

### Motivação

- Na escada (F-08, [FRD](exercise-ladder/frd-exercise-ladder.md)), cada exercício aparece só quando o cartão vence e está no degrau certo. Quem quer treinar mais um tipo (ex.: escuta) não tem como.
- Foi a alternativa comparada à escada no brainstorming de 2026-12-15 e ficou fora para manter o esforço do usuário ligado ao agendamento.

### Para discutir ao retomar

- O treino livre afeta o FSRS ou é só prática (como a F-20)?
- O sorteio reaproveita o da F-20 (pesos por estado de domínio)?
- Reaproveita o material gerado para a revisão ou gera material próprio (custo)?

## I-09 — Mascote

**Registrada em:** 2026-12-21 · **Status:** em incubação

### Ideia

Um mascote para o app, como a coruja do Duolingo: presente na tela inicial, nas comemorações ao fim da sessão e na marca (ícone, landing page, vídeos curtos).

### Motivação

- A repaginação busca uma identidade "meio-termo": alegre na tela inicial e nas comemorações, sóbria durante a revisão. Um mascote reforça a parte alegre e a motivação para voltar (junto com a ofensiva da F-12).
- Ficou fora da primeira versão da identidade (2026-12-21) para não depender de ilustrações; a identidade começa só com logo, cor e tipografia, deixando espaço para o mascote.

### Para discutir ao retomar

- Quem produz as ilustrações e como manter a consistência entre poses e estados (comemorando, triste, dormindo)?
- Um mascote para os dois idiomas ou uma variação por idioma?
- Onde ele aparece sem atrapalhar a revisão, que deve continuar sóbria?

## I-10 — Fala gravada em vídeo com feedback

**Registrada em:** 2026-12-21 · **Status:** em incubação

### Ideia

O usuário se grava em vídeo falando, no idioma que estuda, sobre um assunto (proposto pelo app ou livre), anexa o vídeo na plataforma e recebe um feedback: como se expressou, vocabulário, gramática, naturalidade e pronúncia.

### Motivação

- Fecha o ciclo do app: os termos entram pela captura (inclusive de vídeos do YouTube, F-17) e voltam como produção do próprio usuário, por escrito (F-20 e diário, F-18) e falada.
- Falar sobre um tema por alguns minutos treina a fluência, o que a revisão e a prática de frases curtas não cobrem.
- Lembrada na discussão do nome e da identidade (2026-12-21): o app não deve ficar limitado ao áudio de referência.

### Para discutir ao retomar

- É uma variação do diário por áudio da [F-18](project-overview.md) (gravação → transcrição → avaliação) ou uma funcionalidade própria? O que o vídeo acrescenta além do áudio (linguagem corporal, apresentação) e se a avaliação usa a imagem ou só a fala.
- Armazenamento: vídeos são arquivos grandes; o [ADR 0018](adr/0018-audio-storage-vps-volume.md) prevê R2 quando houver arquivos grandes, e as gravações hoje ficam fora do backup.
- Custo de transcrição e avaliação por minuto de fala, e limite diário.
- Temas sugeridos pela IA incentivando o uso dos termos em aprendizado (como na F-18).

## I-11 — Captura escrevendo em português

**Registrada em:** 2026-12-22 · **Status:** promovida em 2026-12-23 a [F-24](project-overview.md#f-24--captura-escrevendo-em-português)

### Ideia

Na captura, o usuário escreve o que quer dizer em português e o app sugere como se diz no idioma ativo. Ao escolher uma sugestão, ela vira o termo capturado, com o enriquecimento normal.

### Motivação

- Em 2026-12-22, em produção, o usuário quis adicionar "bom dia" em coreano sem saber escrever a palavra: precisou ir ao Google Tradutor e voltar ao app.
- Vale para qualquer idioma em que o usuário ainda não domina a escrita (Hangul para iniciantes) e para termos que ele só conhece em português.

### Para discutir ao retomar

- **Várias opções, não uma tradução:** "bom dia" em coreano é 안녕하세요 (o cumprimento usado a qualquer hora) ou 좋은 아침이에요 (literal, pouco usado). A IA deve devolver 2–3 candidatos com explicação curta em pt-BR, nível de fala e romanização, e o usuário escolhe.
- **Candidatos são expressões diferentes, não níveis de fala da mesma:** no coreano o enriquecimento já mostra a tabela de formas por nível de fala, então 안녕 (forma informal de 안녕하세요) não deve aparecer como candidato separado (observação do usuário sobre o mockup, 2026-12-22).
- A escolha preenche só o campo do termo (a frase de contexto continua opcional) ou também sugere uma frase?
- Uma chamada síncrona à IA na captura (o usuário espera a resposta), atrás do port `LLMProvider`, com custo no limite diário; prompt por idioma.
- Registrar que o termo veio do português (origem da captura) para métricas ou para o modelo do aprendiz?
- Na repaginação, o mockup da captura já reserva o lugar: o link "Não sabe escrever? Escreva em português" abaixo do campo do termo.

## I-12 — Adicionar termo a partir da frase na revisão

**Registrada em:** 2026-12-22 · **Status:** em incubação

### Ideia

No verso do cartão (e talvez no detalhe do termo), tocar numa palavra das frases de exemplo para adicioná-la como termo novo, já com a frase como contexto, sem sair da revisão.

### Motivação

- O usuário encontra palavras novas nas frases de exemplo enquanto revisa no celular; hoje copia cada uma e depois importa a lista pela captura (por isso a captura e a importação ficam no celular na repaginação).

### Para discutir ao retomar

- **Foco da revisão:** parar no meio da sessão para adicionar um termo pode atrapalhar (ponto levantado pelo usuário). Só vale se a captura for quase instantânea: tocar na palavra, confirmar e voltar ao cartão, sem formulário.
- Alternativa sem interromper: marcar palavras durante a revisão e revisar a lista ao fim da sessão (como um "carrinho" de termos).
- Selecionar expressões de várias palavras (phrasal verbs, 마음에 들다) e não só uma palavra.
- A frase de exemplo vira a frase de contexto do novo termo?

## I-13 — Cadastro com o Google e recuperação de senha

**Registrada em:** 2026-12-22 · **Status:** promovida em 2026-12-23 a [F-22](project-overview.md#f-22--contas-convites-e-controle-de-acesso); acesso só por convite

### Ideia

Na tela de login, permitir cadastrar-se com a conta do Google e recuperar a senha pelo link "Esqueci minha senha".

### Motivação

- Pedido do usuário ao desenhar o login da repaginação; o mockup já reserva o lugar dos dois.
- Hoje a conta e a troca de senha dependem da linha de comando no servidor.

### Para discutir ao retomar

- **Muda o [ADR 0003](adr/0003-auth-password-server-side-sessions.md)**, que decidiu por contas criadas só pela CLI, sem cadastro público, e recuperação de senha também pela CLI. Precisa de um ADR novo.
- **Quem pode se cadastrar:** o app é pessoal e cada conta gasta IA e áudio pagos. Lista de e-mails permitidos, convite ou cadastro aberto com limites?
- **Google na PWA:** o ADR 0003 descartou o OAuth porque, no iOS, o redirecionamento autentica o navegador e não o app instalado. Os usuários atuais usam Android; testar lá.
- **Conta existente:** o que fazer quando o e-mail do Google já tem conta com senha.
- **Recuperação de senha:** exige um serviço de envio de e-mail (não existe hoje), link de uso único com validade curta e resposta igual para e-mail cadastrado ou não.
- **Texto do botão:** "Continuar com o Google" serve para cadastrar e para entrar; "Cadastrar" só cobre o primeiro acesso.

## I-14 — Descoberta de palavras frequentes

**Registrada em:** 2026-12-23 · **Status:** em incubação

Era a F-16, planejada como E6 com a versão inicial do modelo do aprendiz (F-19). Saiu do MVP porque o usuário prefere adicionar palavras que viu em uso ou que quis dizer; receber uma série de palavras sem contato prévio pode não interessar.

### Para discutir ao retomar

- Alguém do beta sente falta de um ponto de partida? Quem começa um idioma do zero é o caso mais provável.
- Fontes e licenças, inclusive para o coreano (q14 do overview).
- Apresentar as palavras dentro de uma história (F-15) resolveria a falta de contexto?

### Especificação original (F-16)

**Objetivo original:** dar um ponto de partida para quem não tem uma lista própria de palavras (cold start) e complementar o vocabulário com os termos mais úteis do inglês.

**Fontes de dados** (verificar licença antes de importar e registrar fonte e licença em `WordList`):
- NGSL (New General Service List): lista para aprendizes, com licença aberta.
- Biblioteca `wordfreq`: frequências agregadas de várias fontes.
- Listas baseadas em legendas de filmes e séries (ex.: SUBTLEX-US), mais próximas do inglês falado em vídeos.
- Listas específicas de phrasal verbs (ex.: PHaVE List), pois listas de palavras isoladas não capturam termos de várias palavras.
- Oxford 3000/5000 possui direitos autorais: **não importar** sem verificar a licença.

**Faixas de frequência:** palavras agrupadas por posição no ranking (ex.: 1–1000, 1001–2000...).

**Fluxo principal:**
1. Botão "Descobrir palavras" apresenta um lote de N termos (padrão: 10) da faixa atual do usuário, cada um com uma frase de exemplo curta.
2. Ações por termo: **"Já sei"**, **"Adicionar para estudar"** e **"Pular"**.
   - "Já sei" registra o lema como conhecido no modelo do aprendiz (F-19), **sem criar cartões**.
   - "Adicionar" cria um `Term` com origem `frequency_list` e enfileira o enriquecimento (F-02).
   - "Pular" adia o termo (não volta a aparecer por um período configurável).
3. **Adaptação:** se o usuário marca quase tudo de um lote como conhecido, o sistema avança de faixa; se marca muitos como desconhecidos, permanece ou recua.

**Regras:**
- Nunca sugerir termos já existentes no banco do usuário ou marcados como conhecidos.
- Termos marcados como conhecidos podem ser reativados pelo usuário.

**Teste de nivelamento (opcional):**
- Amostra de palavras de cada faixa, respondidas com "sei / não sei".
- Inclui uma parcela de **pseudopalavras** (palavras inventadas com aparência de inglês, ex.: 10–20% dos itens). Marcar "sei" numa pseudopalavra indica superestimação, e o resultado é corrigido.
- Resultado: tamanho estimado de vocabulário e faixa inicial.

**Pacotes temáticos:** a IA gera listas por domínio (ex.: desenvolvimento de software, reuniões, viagens), cruzadas com dados de frequência e filtradas pelo modelo do aprendiz.

## I-15 — Conversação com a IA

**Registrada em:** 2026-12-23 · **Status:** em incubação

### Ideia

Conversar por voz com a IA no idioma estudado, para praticar sem depender de outra pessoa.

### Para discutir ao retomar

- **Diferencial:** apps de conversa genéricos já existem. O ganho aqui seria a conversa conhecer os termos e o nível do usuário, criar situações para usá-los e devolver os erros para a revisão.
- Conversa em tempo real ou por turnos (gravar, transcrever, responder com o TTS atual), mais simples e barata.
- Custo por minuto e limite por usuário.
- Correção durante a conversa ou só no fim, para não travar a fala.

## I-16 — Monitoramento de uso e custo

**Registrada em:** 2026-12-23 · **Status:** em incubação

### Ideia

O operador acompanha quanto cada usuário gasta e quais funcionalidades são usadas, para controlar o custo e decidir prioridades.

### O que já existe

- `provider_call_logs` grava usuário, operação, modelo, custo estimado e erro de cada chamada de IA e de áudio.
- Revisões, práticas, termos e dias estudados já têm usuário e data. O uso do que não grava nada (ex.: tocar um áudio) não é medido.

### Caminho sugerido

1. **Relatório por comando** na CLI administrativa: custo por usuário e operação, usuários ativos e uso por funcionalidade, no período. Sem tela nem serviço novo.
2. **Painel pronto** (ex.: Metabase ou Grafana), só leitura no banco e acessível por túnel SSH, se o relatório não bastar.
3. **Aplicação própria** só se for preciso agir pela tela (convidar, bloquear, mudar limites).

### Para discutir ao retomar

- Excluir a conta apaga também os registros de custo (`ON DELETE CASCADE`); decidir na F-22 se o gasto anônimo é mantido.
- Mostrar números, não conteúdo: diário, frases e gravações não aparecem no monitoramento. Informar a coleta na política de privacidade.
- Alerta quando o gasto do dia passar de um valor.

## I-17 — Lembretes por notificação no celular

**Registrada em:** 2026-12-25 · **Status:** promovida em 2026-12-26 à funcionalidade F-25 ([FRD](reminders/frd-reminders.md)), que responde às questões abaixo

### Ideia

Enviar notificações no celular para lembrar o usuário de usar o app.

### O que já existe

- O app é uma PWA com service worker, e os usuários atuais usam Android.
- Os cartões a revisar, a meta do dia e a ofensiva já são calculados no servidor.
- Lembretes ficaram fora do escopo da [repaginação](redesign/frd-redesign.md).

### Para discutir ao retomar

- **Quando avisar:** horário fixo escolhido pelo usuário, só com cartões a revisar ou só com a ofensiva em risco; não avisar quem já estudou no dia.
- **Quantidade:** no máximo um por dia, para não virar incômodo, e como desligar.
- **Permissão:** em que momento pedir, já que uma recusa é difícil de reverter.
- **Texto:** o que dizer e se muda conforme a situação.
- **Vários idiomas:** um aviso só ou um por curso.
- **Técnica:** verificar o suporte atual a notificações push em PWA (Android e iPhone), quem dispara no horário (o worker) e o fuso do usuário. Exige ADR.
- **Domínio Nexo:** a permissão e a inscrição valem por endereço; ativar antes da troca de domínio obrigaria a pedir de novo.

## I-18 — Compartilhar resultados nas redes sociais

**Registrada em:** 2026-12-25 · **Status:** em incubação

### Ideia

Compartilhar o resultado do fim da revisão nas redes sociais e ter um botão de compartilhar também na ofensiva. Outros apps usam essa estratégia para gerar engajamento nas redes.

### O que já existe

- O fim da sessão mostra a % de acertos; a tela da ofensiva mostra dias seguidos, recorde e total estudado.

### Para discutir ao retomar

- **Formato:** imagem pronta com a identidade do Nexo, texto com link ou os dois; proporção para stories e para feed.
- **Conteúdo:** quais números aparecem e se o usuário escolhe. Nenhum dado pessoal nem frase sem ele ver antes.
- **Onde e quando:** fim da revisão, ofensiva e marcos (ex.: 7, 30 e 100 dias).
- **Para onde leva:** o beta é só por convite (F-22); decidir o que vê quem chega pelo link.
- **Técnica:** verificar o suporte atual ao compartilhamento nativo do navegador com imagem e a alternativa no desktop (baixar ou copiar).
- **Marca:** Nexo ainda é nome provisório; o que for publicado fica nas redes. Mockup aprovado antes de implementar.

## I-19 — Página de apresentação (landing page)

**Registrada em:** 2026-12-27 · **Status:** em incubação

### Ideia

Uma página pública que apresenta o app: a proposta, como se aprende com ele e um vídeo do sistema funcionando. Um botão leva ao login ou ao cadastro.

### Motivação

- Ser a porta de entrada para quem quer conhecer o app sem precisar criar uma conta. Hoje, quem abre o endereço vê só a tela de login.

### O que já existe

- O `README.md` já explica a proposta e o método em linguagem simples; serve de base para o texto.
- A identidade visual está definida ([identidade](redesign/identity.md)).

### Para discutir ao retomar

- **Cadastro:** o beta é só por convite (F-22); decidir o que oferecer a quem chega sem convite (só apresentação, lista de espera, pedido de convite).
- **Endereço:** na raiz do domínio, com o app em outro caminho, ou num endereço próprio. Mudar o endereço do app afeta quem já o instalou e a permissão de notificações, que vale por endereço.
- **Vídeo:** gravação de tela ou feito com IA, duração, legenda e onde hospedar. Precisa mostrar o app real.
- **Imagens:** capturas de tela com uma conta de demonstração, sem dados dos usuários; servem também para o `README.md`.
- **Quem já tem conta:** se vai direto para o app quando a sessão está ativa.
- **Relação com outras ideias:** é o destino natural dos links da [I-18](#i-18--compartilhar-resultados-nas-redes-sociais), e o mascote da [I-09](#i-09--mascote) também a cita.
- **Marca:** Nexo ainda é nome provisório; resolver antes de divulgar. Mockup aprovado antes de implementar.

## I-20 — Convidar a instalar o app

**Registrada em:** 2026-12-30 · **Status:** a fazer antes do primeiro convite

### Ideia

Depois do cadastro, no celular, informar que o Nexo pode ser instalado e ajudar a pessoa a instalar pelo navegador certo.

### Motivação

- O link do convite abre no navegador, e quem é novo não tem como saber que existe um app para instalar.
- No celular do usuário, o link abriu no **Samsung Internet**, que deixou o Nexo com cores escuras. Segundo ele, um app instalado por esse navegador fica com a mesma aparência, o que já aconteceu antes.

### O que já se sabe (2026-12-30)

- O Android decide onde o link abre: no navegador padrão ou no app instalado. O Nexo não controla isso.
- O Nexo só tem tema claro e não declara `color-scheme`. O navegador pode então escurecer as cores por conta própria.
- A Samsung documenta que uma opção do navegador respeita o `color-scheme` da página, mas desenvolvedores relatam versões que o ignoram. Declarar que o app é claro é barato e vale testar, sem contar só com isso ([Samsung](https://developer.samsung.com/internet/blog/en/2020/12/15/dark-mode-in-samsung-internet), [relatos](https://forum.developer.samsung.com/t/websites-dark-mode-gets-overridden-by-samsung-internets-dark-mode/22937)).

### Para discutir ao retomar

- **Onde avisar:** na tela de boas-vindas, no início ou nos dois; com que frequência; e como não aparecer para quem já instalou.
- **Navegador:** no Samsung Internet, orientar a abrir no Chrome antes de instalar. Decidir se o aviso vem já na abertura do convite, para a pessoa não se cadastrar num navegador e instalar por outro, onde teria de entrar de novo.
- **Botão ou instruções:** verificar em quais navegadores o app consegue abrir o pedido de instalação; nos demais, mostrar o passo a passo.
- **Teste:** Chrome e Samsung Internet no Android, com o modo escuro do celular ligado e desligado. Mockup aprovado antes de implementar.

## I-21 — Deploy por release

**Registrada em:** 2026-12-30 · **Status:** em incubação

### Ideia

Separar o merge do deploy: juntar mudanças na `main` e publicar só quando o usuário decidir, como uma release.

### Motivação

- Todo merge na `main` vai para produção e reinicia o app, mesmo quando só a documentação mudou. A tag das imagens é o SHA do commit, então os containers são recriados ainda que o conteúdo seja igual.
- Dos 40 deploys mais recentes, 13 têm título de documentação, e 11 precisaram de mais de uma tentativa.
- O usuário segura merges para não interromper quem está usando o app.

### O que já existe

- O `deploy.yml` já publica uma versão escolhida pelo SHA (`workflow_dispatch`), hoje usado só para rollback.

### Caminhos possíveis (a discutir)

- **A. Deploy sob demanda (sugerido):** o merge na `main` roda o CI e gera as imagens; um comando publica a versão e cria uma release no GitHub, com a lista do que entrou. O rollback usa o mesmo caminho.
- **B. Pular o deploy quando só a documentação mudou:** a menor mudança. Não resolve juntar funcionalidades nem escolher a hora.
- **C. Branch `production`:** o merge vai para a `main`, e o deploy sai de outra branch. Efeito parecido com o da A, com mais uma branch para manter em dia.
- **D. Branch intermediária (`develop`) antes da `main`:** a `main` continua igual à produção, mas cada mudança passa por dois PRs, e o squash merge entre branches longas tende a gerar conflitos.

### Para discutir ao retomar

- **Funcionalidade incompleta:** em qualquer caminho, uma publicação leva tudo o que está na `main`. Manter o que não está pronto na branch da funcionalidade ou escondido no app.
- **Correção urgente** com mudanças não publicadas na `main`: publicar tudo ou partir da última release.
- **Acúmulo:** releases grandes, com várias migrações, são mais arriscadas e mais difíceis de desfazer. Definir um limite ou uma frequência.
- **Horário:** publicar na hora ou agendar para quando ninguém usa o app.
- **Conexão SSH:** o deploy tentar de novo sozinho quando a conexão expira. Independe do caminho escolhido.
- **Decisões que mudam:** ADRs [0011](adr/0011-ci-cd-auto-deploy-with-rollback.md) e [0012](adr/0012-branching-pr-squash-merge.md), a regra do ambiente `production`, o runbook e o `AGENTS.md`.

## I-22 — Minhas frases do dia a dia

**Registrada em:** 2026-12-30 · **Status:** em incubação; o usuário quer começar logo depois do YouTube ([I-01](#i-01--feed-dos-canais-de-inglês-do-youtube))

### Ideia

Um lugar para guardar as frases que o usuário diz no dia a dia, no idioma que está aprendendo, para **decorar e falar sem olhar**. Ex.: "Amor, vamos jantar fora hoje?" fica guardada em inglês, com o que é preciso para usá-la.

### Motivação

- São frases da vida do próprio usuário, que ele pode usar no mesmo dia, e não exemplos genéricos.
- O que uma pessoa diz no dia a dia muda pouco de um idioma para outro: a coleção pode servir a todos os cursos.

### O que já foi conversado (2026-12-30)

**Primeira entrega: registrar e consultar.** O usuário pratica por conta própria.

- **Nome:** "Minhas frases". "Ilhas idiomáticas" foi descartado: não encontramos o nome em português como técnica de estudo, e ele lembra "expressão idiomática". A ideia original (*language islands*, de Boris Shekhtman: falas ensaiadas nas quais a pessoa se apoia numa conversa) inspira as categorias.
- **Lugar:** área própria, separada dos termos, com entrada pelo mesmo botão "Adicionar", escolhendo entre palavra e frase.
- **Entrada:** uma só caixa de texto, que aceita português ou o idioma estudado. O app percebe o idioma e permite corrigir se errar. Em português, ele traduz de forma natural; no idioma estudado, mantém a frase e traduz para o português.
- **Frase com erro:** se a frase no idioma estudado tiver erro, o app mostra a sugestão e o usuário escolhe; nunca troca sem avisar. Se estiver correta, não sugere nada.
- **Tom:** sem campo no formulário, para não poluir a tela. A IA deduz e mostra no resultado (ex.: "Informal · com o parceiro"); tocar ali permite trocar o tom e refazer a frase.
- **Detalhes da frase:** tradução que o usuário pode corrigir, áudio normal e mais lento, quando usar, outro jeito de dizer (só quando muda o tom ou a situação), explicação das partes (com romanização no coreano) e um mini diálogo com uma resposta provável.
- **Lista:** por categorias criadas pelo usuário, com a frase em português à vista e a tradução escondida até tocar. Já permite praticar sozinho.

**Entregas seguintes:**

1. Repetição espaçada numa **prática separada** da revisão de termos, com um aviso no início ("5 frases para praticar"): o app mostra o português, o usuário fala em voz alta, confere com o áudio e diz se lembrou.
2. Levar as frases para outro idioma estudado.
3. Variações da frase ("vamos **ao cinema** hoje?") e categorias sugeridas pelo app.

**Para não refazer a base depois:** a frase é separada do termo, tem uma versão por idioma e guarda qual versão o usuário escreveu. Ao levar para outro idioma, a tradução parte dessa versão e usa a outra como apoio.

### Relação com o que existe

- **[F-24](project-overview.md#f-24--captura-escrevendo-em-português):** também parte do português, mas só para palavras e expressões curtas, que viram termos.
- **[I-02](#i-02--frases-completas-capturadas-como-termo):** uma frase inteira digitada na captura de termos poderia vir para cá; discutir as duas juntas.
- **[I-12](#i-12--adicionar-termo-a-partir-da-frase-na-revisão):** adicionar ao vocabulário uma palavra da frase é a mesma necessidade.
- **Outros apps**, pelas descrições nas lojas, sem teste: [SpeakIt](https://apps.apple.com/us/app/-/id6760209336) (o mais parecido), [Language Island](https://apps.apple.com/app/id6754262334) e [Flexling](https://apps.apple.com/app/id6795929755) (toca a frase conhecida, faz uma pausa e toca a resposta). O diferencial aqui seria juntar frases, vocabulário e ofensiva, e levar as frases entre idiomas.

### Riscos

- **Gaveta esquecida:** guardar frases e nunca voltar a elas. Depois de algumas semanas de uso, ver quantas foram cadastradas e se foram reabertas; isso decide a prioridade da repetição.
- **Frase pouco natural:** o usuário vai decorar e não tem como perceber o erro, sobretudo no coreano.
- **Limite do método:** decorar não ensina a montar frases novas. Complementa o vocabulário, não o substitui.

### Para discutir ao retomar

- Tamanho máximo da frase e custo de IA e de áudio por frase, dentro dos limites da conta.
- Uma ou várias categorias por frase, e se é obrigatória.
- Cadastrar ou praticar uma frase conta para o dia estudado?
- Mockup aprovado antes de implementar.

## I-23 — Diário com apoio do português

**Registrada em:** 2026-12-30 · **Status:** em incubação; insumo para o FRD do [diário (F-18)](project-overview.md#f-18--diário), item 2 do ciclo 2

### Ideia

Permitir que o diário seja útil também para quem está começando um idioma. Para o usuário, o diário é principalmente o **registro do dia**; a avaliação ajuda a melhorar a escrita aos poucos.

- **a) Escrever em português:** o app traduz a entrada para o idioma estudado.
- **b) Misturar os idiomas:** o usuário escreve o que sabe no idioma estudado e completa em português. O app entende que o trecho em português é o que ele não soube dizer e o traduz durante a correção.
- **c) Levar uma entrada para outro idioma:** uma entrada escrita em inglês ganha a versão em coreano, sem escrever o mesmo diário duas vezes. **Fica para uma versão mais avançada do app** (decisão de 2026-12-30).

### Motivação

- Escrever um diário no começo é muito difícil, ainda mais quando o idioma tem outro alfabeto, como o coreano.
- O usuário pode escrever bem em inglês e ainda não saber escrever nada em coreano, com os dois cursos ativos no app.

### O que muda na F-18

- A especificação atual pressupõe que o usuário já escreve no idioma estudado.
- **Métricas e evolução:** texto traduzido pelo app não é produção do usuário. Métricas, nível estimado e padrões de erro devem considerar só o que ele escreveu no idioma estudado.
- **Original imutável:** a tradução é uma versão ligada à entrada, sem substituir o que foi escrito.

### Para discutir ao retomar

- **Ponto de partida (sugestão):** a mistura (b) cobre também a entrada toda em português (a), e o usuário aumenta aos poucos a parte no idioma estudado.
- **Para a tradução ensinar:** destacar os trechos que vieram do português, oferecer adicioná-los ao vocabulário ou pedir para reescrever uma ou duas frases?
- **Correção:** num texto de iniciante quase tudo teria correção. O trecho em português conta como um dos 3 pontos prioritários ou aparece separado?
- **Outro idioma (c):** a versão precisaria ser simplificada para o nível do usuário no outro idioma, ou ele não conseguiria lê-la.
- **Relação com a [I-22](#i-22--minhas-frases-do-dia-a-dia):** guardar uma frase do diário em "Minhas frases"; levar conteúdo entre idiomas é a mesma necessidade nas duas.
- **Custo e privacidade:** cada tradução é mais uma chamada de IA com o conteúdo mais pessoal do app.
