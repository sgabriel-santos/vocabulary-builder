# Ideias

Caderno de ideias que surgiram durante o desenvolvimento e que **ainda não fazem parte do escopo**. Elas ficam aqui para não se perderem e para serem retomadas e aprofundadas mais tarde.

- Cada ideia recebe um código `I-xx`, que não se confunde com as funcionalidades `F-xx` do [`project-overview.md`](project-overview.md).
- Uma ideia **não autoriza implementação**. Para entrar no escopo, ela precisa ser discutida, virar uma funcionalidade `F-xx` no overview e ser posicionada no roadmap ou no [plano de entregas](delivery-plan.md).
- Quando uma ideia for promovida ou descartada, atualize o status e registre o motivo.

| Código | Ideia | Status |
|---|---|---|
| [I-01](#i-01--feed-dos-canais-de-inglês-do-youtube) | Feed dos canais de inglês do YouTube | Em incubação |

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
