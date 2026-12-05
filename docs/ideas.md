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
