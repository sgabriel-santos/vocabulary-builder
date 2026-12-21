# Levantamento da interface atual (antes da repaginação)

**Data:** 2026-12-21 · **Base:** `main` em f9d8f4e (F-08 concluída, exceto a validação da lacuna)

Primeiro passo da trilha de design (levantamento → identidade → design system → mockups → validação → código). O objetivo é ter um ponto de partida comum: o que existe hoje, o que atrapalha e o que vale manter. Não propõe soluções visuais; isso vem nas próximas etapas.

## Método

- Capturas de tela automáticas (Playwright) de todas as telas autenticadas e do login, em **360 × 780** (celular) e **1280 × 820** (desktop), nos dois idiomas (inglês e coreano), com os dados do banco local.
- Leitura dos componentes de cada tela (`frontend/src/features/`, `components/layout/AppShell.tsx`, `index.css`).
- Notas das checagens anteriores (E2 a F-08) que ficaram guardadas para a repaginação.

Uso por aparelho (decisão de 2026-12-03): **celular = revisão e prática**; **desktop = captura e principalmente importação em lote**. Referência visual: Duolingo.

## Inventário de telas

| Rota | Tela | Uso principal |
|---|---|---|
| `/login` | Login | ambos |
| `/` | Início (resumo da revisão de hoje) | celular |
| `/review` | Sessão de revisão (reconhecimento, múltipla escolha, escuta, lacuna, resumo) | celular |
| `/practice` | Prática (frases com termos sorteados, gravação, avaliação) | celular |
| `/practice/history`, `/practice/rounds/:id` | Histórico e detalhe das rodadas | ambos |
| `/terms` | Lista de termos (busca, filtros, ordenação) | ambos |
| `/terms/:id` | Detalhe do termo (revisão, enriquecimento, frases, prática, ocorrências) | ambos |
| `/capture` | Captura de um termo | ambos |
| `/import` | Importação em lote | desktop |
| `/settings` | Configurações (uso de IA, nível, limites, FSRS, áudio) | ambos |

## Problemas globais

1. **Sem identidade.** Tema neutro padrão do shadcn (preto, branco e cinza; `--primary` preto), fonte Geist, sem logo nem cor de marca. As únicas cores vêm de estados: as barras de força (verde, amarelo, laranja, vermelho), o acerto e o erro da múltipla escolha e o marca-texto amarelo da frase.
2. **Cabeçalho pesado no celular.** São três linhas (marca e idioma; configurações e "Sair"; navegação), cerca de 115 px fixos de 780, ou ~15% da tela. "Sair", que quase não se usa, ocupa um lugar nobre. Os links de navegação são texto cinza pequeno, sem ícones e com pouco contraste para a aba ativa, e ficam longe do polegar.
3. **Navegação não pensada para o celular.** Não há barra inferior. As quatro áreas (Revisar, Praticar, Termos, Importar) têm o mesmo peso, embora "Importar" seja uso de desktop.
4. **Botão flutuante "+" cobre conteúdo.** Ele tampa a data na lista de termos, os sinônimos no detalhe e o texto de ajuda nas configurações, e aparece onde não faz sentido (importação, configurações).
5. **Hierarquia achatada.** Quase tudo é botão `outline` do mesmo tamanho. Ações destrutivas ("Excluir" em rosa) ficam no topo, lado a lado com "Editar"; ações principais não se destacam.
6. **Desktop subaproveitado.** Coluna única de 672 px centralizada, com laterais vazias em todas as telas, inclusive na importação, que é o principal uso do desktop.
7. **Fonte sem Hangul.** A Geist não tem glifos coreanos: o texto coreano cai na fonte do sistema e mistura duas famílias na mesma linha. No Android aparece (fonte Noto do sistema), mas sem controle sobre o resultado. A tipografia nova precisa cobrir latim e Hangul.
8. **Estados pobres.** Carregamento é só o texto "Carregando…"; os estados vazios são uma frase solta; os erros são texto vermelho com "Tentar novamente".
9. **Selos redundantes.** "Em revisão" se repete em quase todo item da lista; as barras de força já dizem mais. O selo "Processando" junta "na fila" e "processando" e confundiu quando vários termos estavam na fila (2026-12-05).

## Por tela

### Início (`/`), celular
- Quase vazia: título, "2 para hoje · 0 novos" e um botão "Começar" pequeno no canto. O resto da tela fica em branco.
- Não há nada que motive a voltar (sequência de dias, progresso, termos dominados), nem atalho para a prática.
- É a primeira tela do dia: o melhor lugar para dar personalidade ao app.

### Sessão de revisão (`/review`), celular
- Bom: frente legível, opções da múltipla escolha grandes e fáceis de tocar, botões de nota fixos embaixo com a nota sugerida destacada.
- O cabeçalho completo continua visível: tira espaço e distrai. Não há modo foco, nem barra de progresso da sessão ("3 de 12"), nem botão de fechar.
- A legenda Again/Hard/Good/Easy (`GradeHelp`) aparece abaixo de todo cartão, mesmo antes de responder: ajuda na primeira semana, depois vira ruído.
- O verso se revela com "Toque para ver o verso", em texto pequeno dentro do cartão. Ideia guardada (2026-12-06): botão grande "Mostrar resposta" na mesma faixa inferior onde depois aparecem os quatro botões de nota (polegar sempre embaixo).
- "Trocar para reconhecimento" é um botão de texto discreto; menu "⋯" e "Desfazer" ficam no topo, longe do polegar.
- Notas em inglês (Again, Hard, Good, Easy) numa interface em pt-BR: decisão anterior, reavaliar só se a identidade pedir.

### Prática (`/practice`), celular
- Estrutura clara (quantidade de termos, termos sorteados, frase, enviar).
- Cada termo tem dois botões ("Ver significados", "Trocar") que competem com o próprio termo.
- Campo de texto pequeno para a tarefa principal da tela; "Enviar" desabilitado em cinza, pouco claro.

### Lista de termos (`/terms`)
- Celular: três seletores de largura total empilhados (status, domínio, ordenação) ocupam ~150 px antes do primeiro termo, com rótulos genéricos ("Todos", "Todos").
- Desktop: **o campo de busca fica espremido e mostra só "Busc"**, porque os três seletores ocupam a linha.
- Item com muita informação no mesmo peso: termo, selo, barras, tipo, traduções, ocorrências e data. Data e ocorrências à direita apertam o texto no celular.
- "Reprocessar com falha" e o aviso de limite diário aparecem como blocos soltos acima da lista.

### Detalhe do termo (`/terms/:id`)
- O mais confuso (já apontado em 2026-12-04). No celular passa de **1.800 px** em coluna única.
- Ordem invertida: as ações (Editar, Reprocessar, Excluir) e o bloco de revisão (próxima revisão, lapsos, suspender) vêm antes do significado, que é o que se procura ao abrir o termo.
- A tradução fica atrás de "Mostrar tradução", um link sublinhado pouco evidente.
- A frase de contexto aparece **três vezes**: entre as frases geradas, como "sua frase de contexto" e em "Ocorrências".
- Muitas ações pequenas soltas: áudio, áudio lento e "Excluir" por frase; "Editar enriquecimento" no meio da página; "Adicionar frase"; "Editar" e "Excluir" por ocorrência.
- Selos de metadados (tipo, CEFR, registro, frequência) sem rótulo visível; dependem do `title`.

### Captura (`/capture`)
- Cinco campos com o mesmo peso (termo, frase de contexto, URL, timestamp, notas). Só os dois primeiros importam quase sempre.

### Importação (`/import`), desktop
- Tarefa principal do desktop numa coluna estreita, com área de texto de três linhas e sem exemplo de conteúdo.
- O botão flutuante "+" aparece no canto, sem relação com a tela.

### Configurações (`/settings`)
- Formulário longo com um único "Salvar" no fim; no celular, quem muda um campo no topo precisa rolar até o fim.
- Mistura informação (gasto de IA hoje, custo médio) com campos de edição; títulos duplicados ("Preferências" e logo depois "Idioma: Inglês").
- Parâmetros técnicos (retenção desejada, dias para dominado, lapsos para problemático) têm o mesmo destaque que os do dia a dia (novos por dia, revisões por dia).

## O que vale manter

- Botões de nota fixos embaixo, com intervalo e nota sugerida.
- Opções grandes na múltipla escolha.
- Barras de força como leitura rápida do domínio; as cores delas podem inspirar a paleta.
- Seletor de idioma com bandeira.
- Áudio sempre ao lado do texto que ele lê.
- Cuidados com a área segura do Android (`env(safe-area-inset-*)`) e com o teclado coreano.

## Entradas para a próxima etapa (identidade)

Perguntas para o brainstorm de identidade:

- **Nome:** manter "Vocabulary Builder" (longo, genérico, cortava em 360 px) ou criar um nome curto com marca própria?
- **Personalidade:** lúdica e celebrativa, como o Duolingo (cores fortes, mascote, comemoração ao fim da sessão), ou calma e focada?
- **Cor:** uma cor principal forte; as cores dos estados (acerto, erro, força) precisam conviver com ela.
- **Tipografia:** família com latim e Hangul (por exemplo Pretendard ou Noto Sans KR), ou par de fontes com fallback controlado.
- **Modo escuro:** desde o início ou depois? O tema já tem a variante `.dark`, mas ela nunca foi desenhada.
- **Motivação:** entra sequência de dias, meta diária ou comemoração? (Isso pode exigir dados novos e vira escopo de produto, não só visual.)
