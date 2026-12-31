# Repaginação: mockups

Terceira etapa da repaginação, depois do [levantamento](audit-current-ui.md) e da [identidade](identity.md). Os mockups ficam num canvas privado do Claude ("Mockups do Nexo", `https://claude.ai/artifact/NJD5wwZ3pquZSsxWq7PhhE`), com 76 quadros navegáveis: 37 telas no celular, as mesmas 37 no desktop e 2 pranchas de variações. As 16 primeiras foram aprovadas pelo usuário em 2026-12-22; no mesmo dia entraram o login, as demais telas do desktop, Configurações, Histórico da prática, detalhe da rodada, o calendário da ofensiva e os cenários alternativos.

## Telas

| Grupo | Telas |
|---|---|
| Login, início, fim da sessão e configurações | Login, Início (ofensiva, meta do dia, revisão pendente), Calendário da ofensiva, Fim da sessão (% de acertos), Configurações |
| Contas e convites (F-22) | Login com Google, convite (passos 1 a 3 e painéis "Saiba mais"), convite inválido, já tem uma conta, ligar o Google |
| Revisão em modo foco | Reconhecimento (frente e verso), Múltipla escolha, Escuta, Lacuna |
| Praticar e termos | Praticar, Avaliação da prática, Histórico, Detalhe da rodada, Termos, Detalhe do termo |
| Captura (celular também) | Um termo, Lista (importar), Escrever em português (F-24) |
| Desktop | As mesmas telas do celular, com layout próprio; Termos vira tabela + painel lateral, e Importar, texto + prévia lado a lado |

## Decisões de tela

- **Navegação no celular:** barra inferior com Início, Revisar, "+" central (captura), Praticar e Termos. No desktop, menu lateral com "Adicionar termo" em destaque e o idioma e as configurações no rodapé.
- **Login:** violeta com o logo e formulário no branco. No celular, o logo fica em cima e o formulário embaixo; no desktop, logo à esquerda e formulário à direita (escolhido em vez do cartão centralizado). Tem botão de mostrar a senha. "Esqueci minha senha" e "Cadastrar com o Google" estão desenhados, mas as funções não existem ([I-13](../ideas.md#i-13--cadastro-com-o-google-e-recuperação-de-senha)).
- **Ofensiva no desktop:** completa no Início (com a semana e a meta) e resumida num cartão do menu lateral nas outras telas, com link para o calendário.
- **Revisão em modo foco:** sem barra de navegação; a legenda dos botões de nota sai de baixo de cada cartão. No desktop, o conteúdo fica numa coluna central e os botões mostram os atalhos que já existem (Espaço revela, 1 a 4 dão a nota, Enter confirma a sugerida e envia a lacuna).
- **Tradução da frase no verso** (2026-12-23): sai do bloco do sentido e fica no cartão branco, logo abaixo da frase (proposta A, escolhida em vez da separada por uma linha).
- **Tradução da frase na aba Origem** (2026-12-25): em texto secundário logo abaixo da frase, com os botões de áudio embaixo, onde já estavam (proposta A, escolhida em vez do áudio à direita da frase). Sem tradução, a frase aparece sozinha.
- **Áudio tocando** (2026-12-23): as ondas do alto-falante acendem em sequência, também no lugar do ícone de tocar; no 0,75×, o texto pulsa (proposta A, escolhida em vez das barras de som e do halo). Com "reduzir movimento" ligado, fica o estado de tocando parado.
- **Animações da revisão** (2026-12-25): a opção certa ganha o ícone com um salto e a errada treme de leve; o cartão novo entra deslizando da direita; a tradução e o verso surgem subindo; a barra de progresso cresce em vez de pular. Todas até 200 ms, sem bloquear os botões. Com "reduzir movimento" ligado, nada se move.
- **Bandeiras e botão Again** (2026-12-25, quadro `BandeirasEAgain`): bandeira antes do nome no seletor de idioma; em Adicionar, no lugar do globo (celular) e dentro da frase do curso (desktop); contorno fino, porque o branco da bandeira da Coreia some no fundo claro. O Again preenchido tem sombra vermelho-escura.
- **Efeitos sonoros** (2026-12-26, quadro `EfeitosSonoros`): chave no bloco Áudio das configurações, abaixo das duas de reprodução automática, com uma linha de ajuda (proposta A, sem tocar amostra ao ligar).
- **Fim da sessão animado** (2026-12-26): comemoração festiva, escolhida em vez da discreta, em sincronia com o som da meta: números do zero ao valor, salto do foguinho, onda, confete e troféu. Passa dos 200 ms das outras animações por acontecer só no fim, sem bloquear os botões.
- **Lembretes** (2026-12-26, F-25, quadros `Lembretes*` e `DesktopLembretes`): no fim da sessão, painel que sobe depois da comemoração (proposta B, escolhida em vez do cartão na tela, que podia passar despercebido). No início sem termos, "Me lembre mais tarde" abaixo dos dois botões. Nas configurações, bloco próprio depois do Áudio (no desktop, no topo da coluna direita). A notificação leva a logo colorida e um ícone pequeno com o "n". Aprovados depois, na mesma data: a oferta em outro celular (`LembretesFimOutroCelular`), o painel esperando a resposta do Android (`LembretesFimEsperando`) e a falha ao ativar (`LembretesFimFalha`). Em 2026-12-27, a lista de horários ficou curta (`LembretesHorario`, proposta A): cerca de 6 horários por vez, aberta com o atual no meio.
- **Fuso nos lembretes** (2026-12-27, F-26, quadros `LembretesFuso` e `DesktopLembretesFusoA`): a linha "Horário do Amazonas" fica logo abaixo de "Horário", antes do texto da ofensiva, no mesmo estilo dele, e só com os lembretes ligados (proposta A). A proposta B, abaixo do título "Lembretes", foi descartada: longe do horário, a linha passou despercebida. O texto é o nome do fuso dado pelo navegador, sem "Padrão", no lugar do nome da cidade.
- **Contas e convites** (2026-12-28, F-22 entrega A, quadros `Contas*` e `DesktopContas*`): cadastro em três passos, porque uma tela só ficou poluída: conta (Google primeiro, depois e-mail e senha), idioma e nível, interesses. Os níveis aparecem numa lista com a explicação de cada um. "Saiba mais" abre um painel com o que o nível e os interesses influenciam, com exemplos no idioma escolhido e tradução. O convite abre direto o cadastro; o login só avisa que o app está em beta.
- **Movimento e tela final do cadastro** (2026-12-30, F-22, quadros interativos `ContasMovimento` e `DesktopContasMovimento`): entre os passos, só o painel do formulário desliza (0,36 s) e a marca fica parada. No fim, dois balões ("Boas-vindas!" e a saudação no idioma do curso) com confete e um botão "Começar". Descartados: o convite a adicionar o primeiro termo, que o início vazio já faz; o campo do primeiro termo na própria tela, que parecia um quarto passo; e o resumo do curso, que perdia a comemoração. Três variações do visual (terceiro balão, cartão roxo e saudação como termo) também foram descartadas.
- **"Vocabulário" em vez de "curso"** (2026-12-30): o app apoia o estudo da pessoa e não é um curso. A interface diz "seu vocabulário de inglês" em Adicionar e Importar, e a tela final diz "Agora é só anotar o que você quer aprender em inglês." "Curso" fica só nos documentos e no código.
- **"Me lembre mais tarde" no tablet** (2026-12-30, F-25): alinhado à esquerda, com o sino na linha vertical dos botões. No celular continua centralizado.
- **Exemplos no campo de Importar** (2026-12-30): vazio, o campo mostra "Exemplos:" e três linhas no idioma ativo, com e sem frase.
- **Faixa da ofensiva** (2026-12-28, quadros `OfensivaSeteDias*` e `DesktopOfensivaSeteDias`): a faixa começa no primeiro dia da ofensiva e, a partir de 7 dias, mostra os 7 até hoje, com "Hoje" no lugar da letra. Substitui a semana de segunda a domingo, em que uma ofensiva de 8 dias aparecia com um só círculo marcado toda segunda. Mostrar sempre os últimos 7 dias foi descartado: no primeiro dia de uso, pareceria que a pessoa já perdeu 6.
- **Limites de IA** (2026-12-28, F-22): uso em porcentagem, com a barra vermelha em 100%. Os avisos continuam amarelos, porque nada falhou: "Você atingiu o limite diário de uso da IA" e "A IA está em pausa por enquanto" (quadro `ContasLimites`).
- **Ofensiva** (2026-12-28, F-22): conteúdo dos três cartões centralizado na vertical e o fuso da conta no rodapé.
- **Escrever em português** (2026-12-30, F-24, quadros interativos `CapturarPt` e `DesktopCapturarPt`): uma resposta no caso comum, e opções só quando a escolha depende da pessoa ("manga"), cada uma começando por quando usar. Antes, o quadro mostrava sempre várias. Os dois balões do logo ocupam a tela enquanto a pessoa escreve e durante a busca, para ela não ficar em branco. Salvar grava direto e volta para Adicionar vazio; descartado voltar ao formulário com o termo preenchido, porque quem não sabia a palavra não tem frase para informar.
- **Captura e importação ficam no celular** (mudança de ideia do usuário): ele copia termos das frases de exemplo durante a revisão e importa pelo próprio celular. O "+" abre a captura com as abas "Um termo | Lista"; fonte, minuto e notas ficam recolhidos em "Mais detalhes".
- **Termos:** filtros por estado em chips com contagem, ordenação discreta, barras de força por termo; selos só para estados especiais ("Na fila" separado de "Processando").
- **Detalhe do termo:** significado primeiro (termo com áudio, tradução, IPA, metadados com rótulo), revisão numa faixa compacta, abas Sentidos / Frases / Prática / Origem, ações (editar, reprocessar, excluir) no menu "⋯". A tradução dos sentidos fica visível (hoje fica atrás de "Mostrar tradução").
- **Praticar:** termos sorteados em cartões com "ver significado" e "trocar" por ícones.
- **Avaliação da prática:** resumo no topo ("2/3 termos bem usados" + naturalidade, calculado dos dados que a avaliação já devolve); veredito por selo com ícone e texto em vez de emoji.
- **Praticar e avaliação no desktop:** duas colunas, com os termos ao lado da frase e, na avaliação, a frase e as correções ao lado do resultado por termo.
- **Captura no desktop:** "Mais detalhes" já aberto ao lado do termo; a lista fica no item Importar do menu, sem abas.
- **Configurações:** blocos separados (idioma, interesses, áudio, uso de IA, avançado e conta). Os parâmetros do FSRS ficam em "Avançado", recolhido no celular. A barra "Alterações não salvas" só aparece quando algo muda. "Sair" sai do cabeçalho e vem para cá.
- **Histórico e detalhe da rodada:** naturalidade em selo com ícone e texto; uma tentativa por vez, em abas, com a mais recente aberta; excluir no menu "⋯".
- **Importar no desktop:** prévia ao lado do texto.

- **Calendário da ofensiva:** abre pelo cartão da ofensiva. Mostra dias seguidos, recorde, total estudado e o mês com os dias marcados, ligados por uma faixa quando são seguidos. O desktop mostra dois meses. Só informa se houve estudo no dia, sem detalhar o que foi feito. Dias estudados em coral suave e só o dia de hoje em coral cheio (escolhido entre quatro opções, porque o laranja forte destoava da paleta); a semana do Início segue as mesmas cores.

- **Conexão lenta ou sem resposta (F-27, 2026-12-28):** a abertura mostra logo, "nexo" e três pontos em fundo claro (a variante violeta foi descartada, porque o Android já abre o app com fundo claro); depois de 4 s, "Está demorando mais que o normal"; telas próprias para sem internet e sem resposta. Na revisão, a opção tocada fica marcada com um indicador enquanto é conferida, e o botão de nota mostra o indicador sem mudar a largura. Quadros e comportamento no [blueprint](../reliability/blueprint-reliability.md) (§3.5).

## Cenários alternativos

Todo estado vazio ou de erro diz o que aconteceu e oferece a próxima ação. A ilustração reaproveita os dois balões do logo, com um ícone por situação.

| Tela | Cenários desenhados |
|---|---|
| Início | Sem nenhum termo (três passos para começar), tudo em dia |
| Ofensiva | Ainda não estudou hoje, perdeu um dia, bateu o recorde (prancha) |
| Revisar | Sem cartões, tudo em dia, limite do dia atingido |
| Termos | Lista vazia, busca sem resultado, termos em preparo ou com falha |
| Detalhe do termo | Em preparo, não reconhecido, confirmação de exclusão |
| Importar | Lista acima do limite de linhas |
| Praticar | Sem termos disponíveis, erro na avaliação (a frase continua no campo) |
| Histórico | Sem nenhuma rodada |
| Login | E-mail ou senha inválidos |
| Padrões gerais | Carregando (esqueleto no lugar do texto), erro ao carregar, avisos de limite de IA, microfone, áudio e confirmação rápida (prancha) |

Os padrões gerais estão desenhados em Termos e valem para as demais telas. Erro de campo segue o padrão de Importar: borda vermelha e mensagem logo abaixo.

## Dados novos (F-12 inicial, puxado para a repaginação)

Ofensiva (dias seguidos), meta diária, contagens de progresso e % de acertos ao fim da sessão.

## Ideias registradas durante os mockups

- [I-11](../ideas.md#i-11--captura-escrevendo-em-português): captura escrevendo em português. Virou a F-24 ([FRD](../portuguese-capture/frd-portuguese-capture.md)).
- [I-12](../ideas.md#i-12--adicionar-termo-a-partir-da-frase-na-revisão): adicionar termo a partir da frase na revisão.
- [I-13](../ideas.md#i-13--cadastro-com-o-google-e-recuperação-de-senha): cadastro com o Google e recuperação de senha. O login já reserva o lugar dos dois.

## Decisões para o FRD

- **Meta diária:** a fila do dia do idioma ativo. "Continuar revisando" não aumenta a meta.
- **Ofensiva:** 1 revisão ou 1 prática marca o dia; vale por conta, não por idioma; perder um dia zera, com o recorde visível. O dia vira à meia-noite de Brasília. O histórico atual já conta, e excluir um termo ou uma rodada não apaga o dia estudado.
- **% de acertos:** nota diferente de Again, sobre todas as respostas do dia no idioma ativo.
- **Tradução dos sentidos:** visível no detalhe do termo; na revisão continua escondida.
- **Prévia da importação no desktop:** automática.
- **Login:** "Esqueci minha senha" e "Cadastrar com o Google" ficam escondidos até existirem (I-13).
- **Captura:** o link "Escreva em português" fica escondido até a I-11.
- **Nome Nexo:** só na interface e no app instalado; repositório, pacotes e domínio continuam.

## Etapas seguintes (concluídas em 2026-12-22)

1. [FRD da repaginação](frd-redesign.md), incluindo o F-12 inicial (escrito em 2026-12-22).
2. [Blueprint](blueprint-redesign.md) e implementação (PRs #38, #39 e #40); overview e plano de entregas atualizados.
