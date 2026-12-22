# Identidade visual

**Data:** 2026-12-22 · **Status:** aprovada (nome provisório)

Segundo passo da trilha de design (levantamento → **identidade** → design system → mockups → validação → código). Registra o que foi decidido e por quê, para o design system e os mockups partirem daqui. O ponto de partida foi o [levantamento da interface atual](audit-current-ui.md).

## Como chegamos aqui

1. Foram exploradas três direções no mesmo esqueleto de telas (início com ofensiva e revisão em modo foco): **Grifo** (caderno e marca-texto), **Brota** (crescimento, lúdica) e **Eco** (violeta e coral, focada). O usuário escolheu a **Eco** pela harmonia de cores e tipografia.
2. O nome "Eco" ficou genérico e preso ao áudio. O app vai além disso: vídeos do YouTube (F-17), diário (F-18), fala gravada em vídeo ([I-10](../ideas.md)). Foram descartados Grifo, Brota (a ideia de crescimento agradou, mas o nome soa mal em português), Ramo, Broto, Trilha, Fio, Viva, Elo e Muda.
3. Para o logo, foram testados alto-falante, balões e perfis de pessoa falando, inclusive uma referência gerada por outro agente. O usuário preferiu os **balões com escritas diferentes**, por mostrarem a diversidade linguística.
4. O nome **Nexo** veio de outro agente, a partir de um prompt com o contexto do app, e foi aceito como provisório.

Exploração completa (canvas privado): https://claude.ai/artifact/SqU94HBBxtXu3o5kzkuW7m

## Nome

**Nexo** (provisório, até surgir um nome melhor; já é melhor que "Vocabulary Builder").

- **Significado:** do latim *nexus*, ligação. Liga a palavra ao contexto em que apareceu, um idioma ao outro e o que entra (captura, vídeos, leitura) ao que a pessoa produz (frases, diário, fala). Em português, "ter nexo" é fazer sentido.
- **Pronúncia:** pt "néc-so"; en /ˈnɛk.soʊ/; ko 넥소.
- **Escrita:** sempre em minúsculas no logotipo (`nexo`); em texto corrido, "Nexo".
- **Assinatura do logotipo completo:** `nexus · 넥소`.
- **Onde muda:** só no que o usuário vê (título, manifesto da PWA, cabeçalho, login). Repositório, pacotes, imagens Docker e domínio não mudam.
- **Riscos conhecidos** (pesam só se o app for divulgado):
  - Hyundai NEXO, SUV a hidrogênio escrito 넥쏘 em coreano e conhecido na Coreia;
  - Nexo, plataforma de criptomoedas;
  - antes de qualquer divulgação, pesquisar registro de marca e domínio.

## Logo

Dois balões de fala sobrepostos: o primeiro, branco, com o **n** em alfabeto latino; o segundo, coral, "respondendo" por cima, com **넥**, a primeira sílaba de 넥소. Mostra a diversidade linguística e soletra a inicial do nome nas duas escritas.

Referência: [`assets/nexo-icon.svg`](assets/nexo-icon.svg).

| Elemento | Especificação (grade de 64) |
|---|---|
| Fundo | quadrado `rx 16`, violeta `#5B4BDB` |
| Balão de trás | branco, canto superior esquerdo, cauda para baixo à esquerda |
| Letra latina | `n`, Space Grotesk 700, violeta |
| Balão da frente | coral `#FF7A59`, contorno violeta de 2,5 para separar do balão de trás, cauda para baixo à direita |
| Letra coreana | `넥`, IBM Plex Sans KR 700, branco |
| Logotipo | ícone + `nexo` em Space Grotesk 700, espaçamento −0,03em |

Regras de uso:

- **Tamanho mínimo:** 28 px (cabeçalho). O favicon (16 px) e o ícone adaptável do Android ainda não foram testados (ver "Pendências").
- **Fundo claro:** o ícone mantém o fundo violeta; não existe versão sem o quadrado.
- **Na interface:** cor chapada; degradê fica fora por enquanto.
- **Para produção:** converter as letras do SVG em contornos (paths). O arquivo de referência usa `<text>` e depende das fontes instaladas.

## Paleta

Base clara. O modo escuro fica para depois (ver "Fora desta etapa").

| Papel | Cor | Uso |
|---|---|---|
| Principal | `#5B4BDB` | botões principais, links, aba ativa, progresso; texto branco por cima (6,0:1) |
| Principal escuro | `#3F31B0` | estado pressionado, sombra de botão |
| Lilás | `#ECE9FF` | fundo de ícones e destaques suaves (violeta por cima: 5,1:1) |
| Coral | `#FF7A59` | conquistas, balão do logo, detalhes; **nunca texto pequeno** (branco por cima: 2,6:1) |
| Tinta | `#22184F` | texto principal (14,9:1 no fundo) |
| Texto secundário | `#5E5A78` | rótulos e apoio (6,1:1 no fundo) |
| Fundo | `#F7F7FB` | fundo das telas |
| Superfície | `#FFFFFF` | cartões, barras |
| Linha | `#E3E1F0` | bordas e divisórias |
| Neutro suave | `#E9E7F5` | trilho de barras de progresso, estados vazios |
| Marca-texto | `#FFE08A` | termo destacado na frase |

Cores de estado: o tom vivo serve para preenchimentos, ícones e números grandes; para texto pequeno, use o tom escuro (todos ≥ 4,5:1 no branco e no fundo).

| Estado | Preenchimento / ícone | Texto | Fundo suave |
|---|---|---|---|
| Ofensiva | `#F0603A` | `#C2410C` | `#FFE7DF` |
| Acerto | `#1F9D6B` | `#14694A` | `#E0F5EC` |
| Atenção | `#B76E00` | `#9A5B00` | — |
| Erro | `#D93A4A` | `#B42335` | — |

Cores que precisam ser distinguidas (acerto × erro, níveis das barras de força) também diferem em claridade, não só em matiz.

## Tipografia

| Papel | Fonte | Por quê |
|---|---|---|
| Títulos, logotipo, números (contadores, ofensiva) | **Space Grotesk** (500, 700) | geométrica e moderna, dá a personalidade da marca |
| Texto, formulários, termos e frases | **IBM Plex Sans** (400 a 700) no latim e **IBM Plex Sans KR** (400, 700) no Hangul | mesma família e mesmo desenho nos dois alfabetos, o que resolve o problema da Geist (levantamento, item 7) |

- A IBM Plex Sans KR sozinha não serve para a interface: não tem nenhuma letra acentuada do português. Por isso a IBM Plex Sans vem antes na pilha (decisão de 2026-12-22).
- Nenhuma delas tem os símbolos fonéticos: a pronúncia (IPA) usa a fonte do sistema.
- Todas são da Google Fonts (licença OFL). No app, servir localmente pelo `@fontsource`, como hoje com a Geist, sem chamada externa.
- A Space Grotesk não tem Hangul: um título com texto coreano cai na IBM Plex Sans KR (`font-family: 'Space Grotesk', 'IBM Plex Sans', 'IBM Plex Sans KR', sans-serif`).

## Forma

- **Cantos arredondados:** 14 px em botões e campos; 18 px em cartões; 16/64 no ícone.
- **Toque:** alvos de no mínimo 44 px. Ações principais do celular ficam embaixo, ao alcance do polegar (navegação inferior, botões de nota, "Mostrar resposta").
- **Ícones de interface:** Lucide, em traço. Chama, cartões e lápis usam o desenho dos mockups (`frontend/src/components/icons.tsx`).

## Tom

Meio-termo, ajustável depois do uso:

- **Alegre** na tela inicial e nas comemorações: ofensiva, meta do dia batida, fim da sessão.
- **Sóbrio** durante a revisão e a prática, para manter o foco.
- **Textos** em pt-BR direto e curto, sem infantilizar.

## Progresso e ofensiva

O usuário quer acompanhar o progresso e ter dias de ofensiva como motivação para voltar. Isso puxa uma **F-12 inicial** ([overview](../project-overview.md), Painel e estatísticas, hoje na Fase 3) para dentro da repaginação: ofensiva com a semana, meta do dia e contagem de termos por estado na tela inicial. O escopo exato, inclusive se precisa de dados novos, fica para o FRD da repaginação, depois dos mockups.

## Fora desta etapa

- **Mascote:** [I-09](../ideas.md). A identidade deixa espaço para ele.
- **Modo escuro:** as cores podem ganhar variantes escuras depois; nada é desenhado nem implementado agora ("o simples bem feito").
- **Degradê no ícone:** testado na exploração; fica para reavaliar.

## Pendências para as próximas etapas

- Testar o ícone em 16 px (favicon) e criar uma versão simplificada se o "넥" não ler.
- Ícone adaptável (*maskable*) do Android: o sistema recorta o ícone em círculo ou outras formas, e só a área central (cerca de 80%) é garantida. Os balões atuais chegam perto das bordas, então a versão adaptável precisa do desenho reduzido.
- Design system: tokens (cores, tipografia, raios, espaçamentos) no tema do Tailwind/shadcn e componentes base.
- Mockups das telas principais: início, revisão, prática, lista e detalhe do termo, captura e importação.
