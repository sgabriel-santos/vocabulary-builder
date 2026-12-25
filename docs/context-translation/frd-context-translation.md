# FRD — Tradução das frases de contexto

> Item 2 do [Ciclo 1](../delivery-plan.md#ciclo-1--beta-fechado) do plano de entregas. Funcionalidade: **F-02** (enriquecimento por IA), com efeito na revisão (F-06) e no detalhe do termo.
> Depende da E1 ([FRD da captura](../term-capture/frd-term-capture.md)), da E2 ([FRD do enriquecimento](../term-enrichment/frd-term-enrichment.md)), da E3 ([FRD da revisão](../spaced-repetition/frd-spaced-repetition.md)) e da F-21 ([FRD de vários idiomas](../multi-language/frd-multi-language.md)); referências como "RN-014 da E2" apontam para esses documentos.
> Decisões tomadas com o usuário em 2026-12-25.

## 1. Visão Geral

As frases de exemplo geradas pela IA têm tradução em pt-BR; as frases de contexto, que o próprio usuário captura, não têm. Como a revisão prefere as frases do usuário, o verso do cartão fica sem tradução justamente nos termos mais bem capturados.

Esta funcionalidade traduz as frases de contexto em segundo plano, numa etapa própria, separada do enriquecimento. A mesma etapa cobre as frases novas, as que já existem e as editadas.

**Por que não no enriquecimento:** reprocessar um termo só para traduzir trocaria os sentidos e as frases da IA e apagaria as edições manuais; editar uma ocorrência não reprocessa o termo; e um termo com edições manuais não é reprocessado por uma captura nova (RN-011 da E2).

**Conceitos:**

- **Frase de contexto**: a frase, opcional, em que o usuário encontrou o termo. Pertence a uma ocorrência.
- **Tradução da frase**: a versão em pt-BR da frase de contexto inteira.
- **Limite diário de custo** e **dia**: os mesmos da E2 (RN-014 da E2).

## 2. Atores

| Ator | Papel |
|---|---|
| Usuário autenticado | Captura e edita frases; vê a tradução na revisão e no detalhe do termo. Só enxerga os próprios dados. |
| Sistema | Descobre as frases sem tradução, pede a tradução à IA, valida e guarda o resultado. |
| Serviço de IA (externo) | Traduz a frase. O mesmo provedor do enriquecimento ([ADR 0015](../adr/0015-llm-provider-gemini.md)). |

## 3. Requisitos Funcionais

### Geração

**RF-001 — Traduzir frases novas.** Toda ocorrência com frase de contexto, vinda da captura individual ou da importação em lote, ganha uma tradução em pt-BR assim que for elegível (RN-001). A captura não espera a tradução.

**RF-002 — Traduzir as frases existentes.** As frases capturadas antes desta funcionalidade são traduzidas sozinhas depois do deploy, sem ação do usuário e sem reprocessar os termos.

**RF-003 — Traduzir de novo ao editar.** Quando o usuário muda o texto da frase de contexto, a tradução anterior é descartada na hora e a frase nova volta a ser elegível. Mudar só a URL ou o minuto não afeta a tradução. Remover a frase remove a tradução.

**RF-004 — Todos os idiomas de estudo.** Vale para inglês e coreano, com a mesma regra.

### Exibição

**RF-005 — Verso do cartão.** Quando a frase da frente é uma frase de contexto com tradução, o verso mostra a tradução logo abaixo da frase, no mesmo lugar e estilo já usados para as frases da IA. Vale para reconhecimento, múltipla escolha e escuta, inclusive depois de "Trocar para reconhecimento". A lacuna não muda: usa frase própria, que já tem tradução.

**RF-006 — Detalhe do termo.** Na aba Origem, cada ocorrência mostra a tradução junto da frase de contexto. Ela fica em texto secundário logo abaixo da frase, antes dos botões de áudio, que continuam onde estão (proposta A, aprovada em 2026-12-25; quadros `TermoOrigemA` e `DesktopTermoOrigemA` do canvas dos [mockups](../redesign/mockups.md)).

**RF-007 — Sem tradução.** Enquanto a tradução não existir (na fila, limite atingido ou falha), a frase aparece sozinha, como hoje, sem aviso, indicador de carregamento ou erro.

## 4. Regras de Negócio

**RN-001 — Elegibilidade.** Uma frase é traduzida quando:
- não tem tradução; e
- o termo tem enriquecimento e não está na fila nem em processamento.

Um termo que falhou no reprocessamento, mas conserva o enriquecimento anterior, é elegível. Termos que nunca foram enriquecidos ou que não foram reconhecidos esperam. Cartões suspensos não mudam nada: as frases deles também são traduzidas.

**RN-002 — Contexto da tradução.** A IA recebe a frase, o termo como apareceu nela, o idioma e, quando houver, o sentido associado à ocorrência (RN-003 da E2), para traduzir o termo com o significado certo. A tradução é da frase inteira, natural em pt-BR, sem explicações nem comentários.

**RN-003 — Nada mais muda.** Traduzir não altera sentidos, frases da IA, edições manuais, estado do termo, material dos exercícios nem agendamento do cartão.

**RN-004 — Reprocessamento e fusão.** Reprocessar o termo mantém as traduções existentes, porque a frase não mudou. Na fusão de termos, a ocorrência leva a tradução junto.

**RN-005 — A resposta nunca vaza.** Antes da resposta, a tradução não aparece na tela. Na múltipla escolha e na escuta, em que a resposta fica só no servidor ([ADR 0016](../adr/0016-review-scheduling-and-session.md)), ela também não é enviada ao navegador antes da resposta.

**RN-006 — Prioridade.** Em segundo plano, a ordem é: enriquecimento, traduções, material dos exercícios e áudio.

**RN-007 — Custo.** As chamadas contam no limite diário de custo do usuário e ficam no registro de chamadas, com operação própria. Com o limite atingido, as traduções daquele usuário param e continuam no dia seguinte, sem contar como falha.

**RN-008 — Validação.** A resposta é validada antes de ser guardada: não pode ser vazia nem passar de 2.000 caracteres (a frase de contexto aceita até 1.000, e o limite de 300 das frases da IA não serve aqui). Resposta inválida tem uma chamada de correção, como na E2 (RN-008 da E2).

**RN-009 — Falhas.** Erro temporário tem até 3 tentativas. Esgotadas, ou com resposta ainda inválida após a correção, a frase fica sem tradução e volta a ser tentada no dia seguinte, até o máximo de **3 dias com falha**. Depois disso, só volta a ser tentada se o usuário mudar a frase. Erro de configuração (ex.: credencial inválida) não conta como falha da frase: as traduções pausam por alguns minutos e tentam de novo. Toda falha vai para o log.

**RN-010 — Tradução igual à frase.** Se a tradução for igual à frase (ex.: a frase já estava em português), ela é guardada, para não ser pedida de novo, mas não é exibida.

**RN-011 — Resultado atrasado.** Se a frase mudar ou for excluída durante a chamada à IA, o resultado é descartado. Uma tradução nunca é guardada para um texto diferente do que foi traduzido.

## 5. Dados

| Campo | Tipo | Obrigatório | Validação | Origem |
|---|---|---|---|---|
| Frase de contexto | texto | não | até 1.000 caracteres (sem mudança) | usuário |
| Tradução da frase | texto | não | 1 a 2.000 caracteres, pt-BR | IA |

O usuário não informa nem edita a tradução.

## 6. Estados e Transições

Estado da tradução de uma ocorrência com frase:

| Estado | Evento | Próximo | Observação |
|---|---|---|---|
| Sem tradução | Frase elegível, dentro do limite de custo | Traduzindo | RN-001, RN-007 |
| Traduzindo | Resposta válida | Traduzida | |
| Traduzindo | Tentativas esgotadas ou resposta inválida | Falhou | RN-009 |
| Traduzindo | Limite de custo atingido ou erro de configuração | Sem tradução | Não conta como falha |
| Traduzindo | Frase editada | Sem tradução | Resultado descartado (RN-011) |
| Traduzindo | Worker reiniciado | Sem tradução | Volta à fila |
| Falhou | Novo dia, com menos de 3 dias de falha | Sem tradução | |
| Traduzida ou Falhou | Frase editada | Sem tradução | Zera a contagem de falhas |
| Qualquer | Frase removida ou ocorrência excluída | — | A tradução deixa de existir |

## 7. Edge Cases e Tratamento de Erros

| Cenário | Comportamento |
|---|---|
| Revisão antes de a tradução ficar pronta | O verso aparece sem tradução; ela surge na próxima vez que o cartão for carregado |
| Termo com várias frases | Cada ocorrência tem a sua tradução; o verso mostra a da frase da frente |
| Mesma frase em ocorrências diferentes | Cada uma é traduzida em separado, porque o termo e o sentido podem ser outros |
| Frase com quebras de linha ou mais de uma sentença | Traduzida inteira |
| Instruções escritas dentro da frase | A frase é tratada como dado, nunca como instrução à IA |
| Edição sem mudança real no texto | A tradução é mantida |
| IA fora do ar | RN-009; a captura, a revisão e o detalhe continuam funcionando |
| Muitas frases antigas de uma vez | Processadas aos poucos, depois do enriquecimento e dentro do limite diário |

Nenhum desses casos mostra mensagem ao usuário (RF-007).

## 8. Fora do Escopo

- Corrigir a tradução à mão; reportar tradução ruim fica para a F-23.
- Traduzir frases próprias do usuário e frases da prática.
- Mudar o enriquecimento, seu prompt ou as traduções das frases da IA.
- Buscar termos pela tradução da frase.
- Destacar o termo dentro da tradução.
- Traduzir para outro idioma além do pt-BR.

## 9. Premissas e Dependências

- O provedor, o modelo e os preços são os já configurados para o enriquecimento.
- O lugar da tradução no verso foi aprovado em 2026-12-23 (proposta A em [mockups](../redesign/mockups.md)).
- Entrega em um único PR, que termina em deploy.

## 10. Critérios de Aceite

1. Capturar um termo com frase resulta, sem ação do usuário, na tradução no verso do cartão e na aba Origem.
2. Depois do deploy, as frases antigas ganham tradução; sentidos, frases da IA e edições manuais ficam idênticos.
3. Editar a frase tira a tradução antiga na hora e traz outra depois; editar só a URL mantém a tradução.
4. A tradução não aparece antes da resposta; na múltipla escolha e na escuta, não está nem na resposta da API.
5. Com o limite diário atingido, nenhuma tradução é pedida; no dia seguinte, continuam.
6. Falha da IA não afeta captura, revisão nem detalhe, e as tentativas param após 3 dias com falha.
7. Uma frase em coreano recebe tradução.

## 11. Questões em Aberto

Nenhuma.
