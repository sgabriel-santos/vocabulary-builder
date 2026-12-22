# Ideias

Caderno de ideias que surgiram durante o desenvolvimento e que **ainda não fazem parte do escopo**. Elas ficam aqui para não se perderem e para serem retomadas e aprofundadas mais tarde.

- Cada ideia recebe um código `I-xx`, que não se confunde com as funcionalidades `F-xx` do [`project-overview.md`](project-overview.md).
- Uma ideia **não autoriza implementação**. Para entrar no escopo, ela precisa ser discutida, virar uma funcionalidade `F-xx` no overview e ser posicionada no roadmap ou no [plano de entregas](delivery-plan.md).
- Quando uma ideia for promovida ou descartada, atualize o status e registre o motivo.

| Código | Ideia | Status |
|---|---|---|
| [I-01](#i-01--feed-dos-canais-de-inglês-do-youtube) | Feed dos canais de inglês do YouTube | Em incubação |
| [I-02](#i-02--frases-completas-capturadas-como-termo) | Frases completas capturadas como termo | Em incubação |
| [I-03](#i-03--cartão-por-sentido) | Cartão por sentido | Em incubação (aguarda validação com o uso da E3) |
| [I-04](#i-04--página-do-vídeo) | Página do vídeo | Em incubação |
| [I-05](#i-05--outros-idiomas-além-do-inglês) | Outros idiomas além do inglês | Em incubação |
| [I-06](#i-06--troca-da-voz-do-áudio) | Troca da voz do áudio | Em incubação |
| [I-07](#i-07--detecção-do-idioma-na-captura) | Detecção do idioma na captura | Em incubação |
| [I-08](#i-08--treino-livre-de-exercícios) | Treino livre de exercícios | Em incubação |
| [I-09](#i-09--mascote) | Mascote | Em incubação |
| [I-10](#i-10--fala-gravada-em-vídeo-com-feedback) | Fala gravada em vídeo com feedback | Em incubação |
| [I-11](#i-11--captura-escrevendo-em-português) | Captura escrevendo em português | Em incubação (próximo ciclo, depois da repaginação) |
| [I-12](#i-12--adicionar-termo-a-partir-da-frase-na-revisão) | Adicionar termo a partir da frase na revisão | Em incubação |
| [I-13](#i-13--cadastro-com-o-google-e-recuperação-de-senha) | Cadastro com o Google e recuperação de senha | Em incubação |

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

**Registrada em:** 2026-12-22 · **Status:** em incubação (próximo ciclo, depois da repaginação)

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

**Registrada em:** 2026-12-22 · **Status:** em incubação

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
