# Repaginação: mockups

Terceira etapa da repaginação, depois do [levantamento](audit-current-ui.md) e da [identidade](identity.md). Os mockups ficam num canvas privado do Claude ("Mockups do Nexo", `https://claude.ai/artifact/NJD5wwZ3pquZSsxWq7PhhE`), com 16 telas navegáveis. Todos os lotes foram aprovados pelo usuário em 2026-12-22.

## Telas

| Grupo | Telas |
|---|---|
| Início e fim da sessão | Início (ofensiva, meta do dia, revisão pendente), Fim da sessão (% de acertos) |
| Revisão em modo foco | Reconhecimento (frente e verso), Múltipla escolha, Escuta, Lacuna |
| Praticar e termos | Praticar, Avaliação da prática, Termos, Detalhe do termo |
| Captura (celular também) | Um termo, Lista (importar), Escrever em português (próximo ciclo, I-11) |
| Desktop | Termos (tabela + painel lateral), Importar (texto + prévia lado a lado) |

## Decisões de tela

- **Navegação no celular:** barra inferior com Início, Revisar, "+" central (captura), Praticar e Termos. No desktop, menu lateral com "Adicionar termo" em destaque e o idioma e as configurações no rodapé.
- **Revisão em modo foco:** sem barra de navegação; a legenda dos botões de nota sai de baixo de cada cartão.
- **Captura e importação ficam no celular** (mudança de ideia do usuário): ele copia termos das frases de exemplo durante a revisão e importa pelo próprio celular. O "+" abre a captura com as abas "Um termo | Lista"; fonte, minuto e notas ficam recolhidos em "Mais detalhes".
- **Termos:** filtros por estado em chips com contagem, ordenação discreta, barras de força por termo; selos só para estados especiais ("Na fila" separado de "Processando").
- **Detalhe do termo:** significado primeiro (termo com áudio, tradução, IPA, metadados com rótulo), revisão numa faixa compacta, abas Sentidos / Frases / Prática / Origem, ações (editar, reprocessar, excluir) no menu "⋯". A tradução dos sentidos fica visível (hoje fica atrás de "Mostrar tradução").
- **Praticar:** termos sorteados em cartões com "ver significado" e "trocar" por ícones.
- **Avaliação da prática:** resumo no topo ("2/3 termos bem usados" + naturalidade, calculado dos dados que a avaliação já devolve); veredito por selo com ícone e texto em vez de emoji.
- **Importar no desktop:** prévia ao lado do texto.

## Dados novos (F-12 inicial, puxado para a repaginação)

Ofensiva (dias seguidos), meta diária, contagens de progresso e % de acertos ao fim da sessão.

## Ideias registradas durante os mockups

- [I-11](../ideas.md#i-11--captura-escrevendo-em-português): captura escrevendo em português. Próximo ciclo; a captura já reserva o link "Não sabe escrever? Escreva em português".
- [I-12](../ideas.md#i-12--adicionar-termo-a-partir-da-frase-na-revisão): adicionar termo a partir da frase na revisão.

## Para decidir no FRD

- Prévia da importação no desktop: automática ao digitar (chama a API a cada pausa) ou com botão "Pré-visualizar", como hoje.
- Tradução dos sentidos visível ou atrás de "toque para ver" (se o objetivo atual for estimular a lembrança).
- Regras da ofensiva e da meta diária (o que conta como dia estudado, fuso, valor padrão da meta).
- Troca do nome para Nexo só na interface (repositório, pacotes e domínio continuam).

## Próximos passos

1. Commit dos mockups (este arquivo + `docs/ideas.md` com I-11 e I-12).
2. FRD da repaginação (`feature-spec-brainstorm`), incluindo o F-12 inicial.
3. Blueprint e implementação; atualizar overview e plano de entregas (F-12 puxado, nome Nexo).
