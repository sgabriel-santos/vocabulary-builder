# Repaginação: mockups

Terceira etapa da repaginação, depois do [levantamento](audit-current-ui.md) e da [identidade](identity.md). Os mockups ficam num canvas privado do Claude ("Mockups do Nexo", `https://claude.ai/artifact/NJD5wwZ3pquZSsxWq7PhhE`), com 30 telas navegáveis: 15 de celular e 15 de desktop. As 16 primeiras foram aprovadas pelo usuário em 2026-12-22; no mesmo dia entraram o login e as demais telas do desktop.

## Telas

| Grupo | Telas |
|---|---|
| Login, início e fim da sessão | Login, Início (ofensiva, meta do dia, revisão pendente), Fim da sessão (% de acertos) |
| Revisão em modo foco | Reconhecimento (frente e verso), Múltipla escolha, Escuta, Lacuna |
| Praticar e termos | Praticar, Avaliação da prática, Termos, Detalhe do termo |
| Captura (celular também) | Um termo, Lista (importar), Escrever em português (próximo ciclo, I-11) |
| Desktop | As mesmas telas do celular, com layout próprio; Termos vira tabela + painel lateral, e Importar, texto + prévia lado a lado |

## Decisões de tela

- **Navegação no celular:** barra inferior com Início, Revisar, "+" central (captura), Praticar e Termos. No desktop, menu lateral com "Adicionar termo" em destaque e o idioma e as configurações no rodapé.
- **Login:** violeta com o logo e formulário no branco. No celular, o logo fica em cima e o formulário embaixo; no desktop, logo à esquerda e formulário à direita (escolhido em vez do cartão centralizado). Tem botão de mostrar a senha. "Esqueci minha senha" e "Cadastrar com o Google" estão desenhados, mas as funções não existem ([I-13](../ideas.md#i-13--cadastro-com-o-google-e-recuperação-de-senha)).
- **Ofensiva no desktop:** completa no Início (com a semana e a meta) e resumida num cartão do menu lateral nas outras telas, com link para o Início.
- **Revisão em modo foco:** sem barra de navegação; a legenda dos botões de nota sai de baixo de cada cartão. No desktop, o conteúdo fica numa coluna central e os botões mostram os atalhos que já existem (Espaço revela, 1 a 4 dão a nota, Enter confirma a sugerida e envia a lacuna).
- **Captura e importação ficam no celular** (mudança de ideia do usuário): ele copia termos das frases de exemplo durante a revisão e importa pelo próprio celular. O "+" abre a captura com as abas "Um termo | Lista"; fonte, minuto e notas ficam recolhidos em "Mais detalhes".
- **Termos:** filtros por estado em chips com contagem, ordenação discreta, barras de força por termo; selos só para estados especiais ("Na fila" separado de "Processando").
- **Detalhe do termo:** significado primeiro (termo com áudio, tradução, IPA, metadados com rótulo), revisão numa faixa compacta, abas Sentidos / Frases / Prática / Origem, ações (editar, reprocessar, excluir) no menu "⋯". A tradução dos sentidos fica visível (hoje fica atrás de "Mostrar tradução").
- **Praticar:** termos sorteados em cartões com "ver significado" e "trocar" por ícones.
- **Avaliação da prática:** resumo no topo ("2/3 termos bem usados" + naturalidade, calculado dos dados que a avaliação já devolve); veredito por selo com ícone e texto em vez de emoji.
- **Praticar e avaliação no desktop:** duas colunas, com os termos ao lado da frase e, na avaliação, a frase e as correções ao lado do resultado por termo.
- **Captura no desktop:** "Mais detalhes" já aberto ao lado do termo; a lista fica no item Importar do menu, sem abas.
- **Importar no desktop:** prévia ao lado do texto.

## Dados novos (F-12 inicial, puxado para a repaginação)

Ofensiva (dias seguidos), meta diária, contagens de progresso e % de acertos ao fim da sessão.

## Ideias registradas durante os mockups

- [I-11](../ideas.md#i-11--captura-escrevendo-em-português): captura escrevendo em português. Próximo ciclo; a captura já reserva o link "Não sabe escrever? Escreva em português".
- [I-12](../ideas.md#i-12--adicionar-termo-a-partir-da-frase-na-revisão): adicionar termo a partir da frase na revisão.
- [I-13](../ideas.md#i-13--cadastro-com-o-google-e-recuperação-de-senha): cadastro com o Google e recuperação de senha. O login já reserva o lugar dos dois.

## Para decidir no FRD

- Telas ainda sem mockup, no celular e no desktop: Configurações, Histórico da prática e detalhe de uma rodada.
- Login: esconder "Esqueci minha senha" e "Cadastrar com o Google" até as funções existirem, ou implementá-las junto com a repaginação.
- Prévia da importação no desktop: automática ao digitar (chama a API a cada pausa) ou com botão "Pré-visualizar", como hoje.
- Tradução dos sentidos visível ou atrás de "toque para ver" (se o objetivo atual for estimular a lembrança).
- Regras da ofensiva e da meta diária (o dia conta com qualquer revisão ou só com a meta batida, fuso, valor padrão da meta).
- Troca do nome para Nexo só na interface (repositório, pacotes e domínio continuam).

## Próximos passos

1. FRD da repaginação (`feature-spec-brainstorm`), incluindo o F-12 inicial.
2. Blueprint e implementação; atualizar overview e plano de entregas (F-12 puxado, nome Nexo).
