# FRD — Captura escrevendo em português (F-24)

> Item 10 do [Ciclo 1](../delivery-plan.md#ciclo-1--beta-fechado) do plano de entregas. Promove a ideia [I-11](../ideas.md#i-11--captura-escrevendo-em-português).
> Depende da E1 ([FRD da captura](../term-capture/frd-term-capture.md)), da E2 ([FRD do enriquecimento](../term-enrichment/frd-term-enrichment.md)), da F-21 ([FRD de vários idiomas](../multi-language/frd-multi-language.md)) e dos limites de IA da F-22 ([FRD de contas](../accounts/frd-accounts.md)); referências como "RN-003 da E2" apontam para esses documentos.
> Decisões tomadas com o usuário em 2026-12-30.

## 1. Visão Geral

Na captura, o usuário escreve em português o que quer dizer, e o app mostra como se diz no idioma ativo. Ele salva a sugestão com um toque, e ela vira um termo comum, com o enriquecimento normal.

Resolve o caso de quem conhece a ideia, mas não a palavra ou a escrita dela: em 2026-12-22, para adicionar "bom dia" em coreano, o usuário precisou ir ao Google Tradutor e voltar.

**Conceitos:**

- **Texto em português**: o que o usuário escreveu ("manga").
- **Sugestão**: uma expressão no idioma ativo, com explicação curta em pt-BR.
- **Distinção**: a frase curta que diz quando usar cada sugestão, se houver mais de uma ("A parte da roupa").
- **Sentido pretendido**: o texto em português, mais a distinção da sugestão salva, se houver.

## 2. Atores

| Ator | Papel |
|---|---|
| Usuário autenticado | Escreve em português, escolhe quando houver opções e salva. Só enxerga os próprios dados. |
| Sistema | Pede e valida as sugestões, reconhece termos já existentes, salva o termo e guarda o sentido pretendido. |
| Serviço de IA (externo) | Devolve as sugestões. O mesmo provedor do enriquecimento ([ADR 0015](../adr/0015-llm-provider-gemini.md)). |

## 3. Requisitos Funcionais

### Entrada

**RF-001 — Acesso.** Na captura de um termo, o link "Não sabe escrever? Escreva em português" fica logo abaixo do campo do termo, no celular e no desktop. Ele abre a tela "Escreva em português".

**RF-002 — Escrever.** A tela tem o campo "O que você quer dizer?" e o botão "Ver como se diz", desativado com o campo vazio. A busca só começa pelo botão (ou Enter), nunca durante a digitação.

**RF-003 — Antes da busca.** Abaixo do campo, dois balões, como os do logo: o primeiro mostra o texto digitado, e o segundo, "?". A legenda é "Descubra como se diz em *coreano*". Com o campo vazio, o primeiro balão mostra "olá", e a legenda é "Escreva uma palavra ou expressão curta".

### Resposta

**RF-004 — Buscando.** Durante a busca, o segundo balão flutua de leve, com três pontos animados; a legenda é "Procurando como se diz em *coreano*…"; e o botão, desativado, mostra "Procurando…". Com "reduzir movimento" ligado, nada se move.

**RF-005 — Resposta única.** No caso comum, a tela mostra uma sugestão, sem nada para escolher: a expressão, a explicação e, no coreano, a romanização e o nível de fala, quando se aplicar.

**RF-006 — Opções.** Quando a RN-002 pedir, a tela pergunta "Qual você quer dizer?" e mostra 2 ou 3 sugestões, com a mais provável já marcada. Cada uma começa pela distinção; a explicação é opcional.

**RF-007 — Termo que já existe.** A sugestão que o usuário já tem no idioma mostra "Você já tem este termo", e o botão vira "Ver termo", que abre o detalhe. Com opções, isso vale para a que estiver marcada.

**RF-008 — Mudar o texto.** Alterar o campo descarta a resposta e volta ao estado da RF-003.

### Salvar

**RF-009 — Salvar direto.** O botão "Salvar *안녕하세요*" salva a sugestão na hora, sem passar pelo formulário da captura. Depois, o app abre a captura de um termo com os campos vazios e mostra "*안녕하세요* salvo", com a ação "Ver termo".

**RF-010 — Sentido no cartão.** O enriquecimento do termo salvo recebe o sentido pretendido e o trata como o sentido encontrado (RN-005).

**RF-011 — Aba Origem.** A captura mostra a linha *Você escreveu: "manga" (a parte da roupa)* logo abaixo do texto capturado. Sem distinção, a linha termina no texto em português.

## 4. Regras de Negócio

**RN-001 — O que é aceito.** Palavras e expressões curtas, com 1 a 100 caracteres depois de remover espaços nas pontas e pelo menos uma letra ou um número. Uma frase inteira, mesmo dentro do limite, não recebe sugestão: a tela pede algo mais curto (§7).

**RN-002 — Uma resposta ou opções.** A IA devolve uma sugestão, a mais natural. Só devolve 2 ou 3 quando a escolha depende de algo que só o usuário sabe:
- o português tem sentidos diferentes ("manga": *mango*, *sleeve*); ou
- o idioma faz uma distinção que muda o uso e que o português não faz ("avó": 할머니, 외할머니).

**RN-003 — O que não vira opção.** Sinônimos, formas do mesmo termo em outro nível de fala (안녕 para 안녕하세요) e traduções literais pouco naturais. Quando o alerta ajudar, ele entra na explicação ("A tradução literal, 좋은 아침이에요, é pouco usada"). Duas sugestões com o mesmo texto normalizado contam como uma.

**RN-004 — O que é gravado.** Salvar segue a captura individual (RF-001 e RN-001 a RN-005 da E1), sem frase de contexto, fonte, minuto nem notas. O sentido pretendido fica guardado na ocorrência e não é editável. O termo entra na fila de enriquecimento como qualquer outro.

**RN-005 — Uso do sentido pretendido.** Complementa a RN-003 da E2:
- a ocorrência com sentido pretendido também é associada a um sentido do enriquecimento, mesmo sem frase de contexto;
- se esse sentido não estiver entre os mais comuns, ele é incluído (RN-002 da E2);
- os demais sentidos comuns continuam no termo;
- na revisão, enquanto o termo não tiver frase do usuário, o cartão usa uma frase de exemplo desse sentido e o destaca no verso. Havendo frase do usuário, valem as regras atuais.

O sentido pretendido vale em todo reprocessamento e acompanha a ocorrência na fusão de termos.

**RN-006 — Termo já existente.** A comparação usa o texto normalizado, no idioma da busca (RN-001 e RN-002 da E1). Pela tela de português, um termo que já existe não recebe nova ocorrência nem é reprocessado, mesmo que o sentido pretendido seja outro.

**RN-007 — Idioma da busca.** O termo é salvo no idioma em que a busca foi feita, ainda que o idioma ativo tenha mudado em outro aparelho nesse intervalo. Nesse caso, aparece o aviso que a captura já usa.

**RN-008 — Custo.** Cada busca conta nos limites de IA da pessoa e global (RN-009 a RN-011 da F-22) e fica no registro de chamadas, com operação própria. Não há limite próprio de buscas. Com um limite atingido, a busca é recusada; a captura no idioma continua.

**RN-009 — Validação e falhas.** A resposta é validada antes de aparecer (§5). Resposta inválida ou falha temporária pode ter nova tentativa automática, desde que a espera total continue compatível com o usuário esperando na tela. Esgotadas as tentativas, vale o aviso de falha.

**RN-010 — Nada além do salvo.** Buscar não grava termo, ocorrência nem histórico do que foi escrito. O texto em português é dado de estudo: não vai para os logs nem para o monitoramento ([ADR 0025](../adr/0025-monitoring-sentry.md)).

**RN-011 — Entrada como dado.** O texto digitado é tratado como dado, nunca como instrução à IA.

## 5. Dados

| Campo | Tipo | Obrigatório | Validação | Origem |
|---|---|---|---|---|
| Texto em português | texto | sim | RN-001 | usuário |
| Expressão | texto | sim | as validações do termo na E1 (até 200 caracteres), no idioma da busca | IA |
| Explicação | texto | sim na resposta única; não nas opções | pt-BR, até 200 caracteres | IA |
| Distinção | texto | só com 2 ou 3 sugestões | pt-BR, até 60 caracteres, diferente entre elas | IA |
| Romanização | texto | só no coreano | até 200 caracteres | IA |
| Nível de fala | opção | não; só no coreano | os níveis já usados no enriquecimento | IA |

Ficam gravados, na ocorrência, só o texto em português e a distinção.

## 6. Estados e Transições

| Estado da tela | Ação ou evento | Próximo |
|---|---|---|
| Escrevendo | "Ver como se diz" | Buscando |
| Buscando | Uma sugestão | Resposta única |
| Buscando | 2 ou 3 sugestões | Opções |
| Buscando | Nenhuma sugestão ou frase inteira | Sem resposta |
| Buscando | Falha | Falha |
| Buscando | Limite atingido | Limite |
| Buscando | Voltar ou sair da tela | — (resultado descartado) |
| Resposta única ou Opções | "Salvar *termo*" | Captura vazia, com confirmação |
| Resposta única ou Opções | "Ver termo" | Detalhe do termo |
| Falha | "Tentar de novo" | Buscando |
| Qualquer um, menos Buscando | Alterar o texto | Escrevendo |

Durante a busca, o campo não pode ser alterado.

## 7. Edge Cases e Tratamento de Erros

Em todos os casos, o texto digitado é mantido e nada é salvo.

| Cenário | Mensagem |
|---|---|
| Nada reconhecido (ex.: "xptz") | "Não achei uma expressão para isso. Confira se está escrito certo ou tente com outras palavras." |
| Frase inteira | "Isso parece uma frase inteira. Escreva só a palavra ou expressão que você quer aprender." |
| Falha da IA ou da conexão na busca | "Não deu para procurar agora. Seu texto continua aqui. Tente de novo." |
| Limite da pessoa atingido | "Você atingiu o limite diário de uso da IA. Escrever em português volta amanhã. Você ainda pode adicionar termos em *coreano*." |
| Limite global atingido ou IA pausada | "A IA está em pausa por enquanto. Você ainda pode adicionar termos em *coreano*." |
| Falha ao salvar | A mensagem de erro da captura; a sugestão continua na tela para tentar de novo |

| Cenário | Comportamento |
|---|---|
| Texto com erro de digitação em português ("obrigdo") | A IA entende o texto pretendido, quando for claro |
| Texto já no idioma ativo ("hello") | A sugestão é o próprio termo, com a explicação |
| Toque duplo em "Salvar" | Um único termo e uma única ocorrência |
| Termo criado em outro aparelho entre a busca e o salvamento | Nada é duplicado; o app avisa que o termo já existia, com "Ver termo" |
| O enriquecimento troca o termo pelo lema ou propõe fusão | As regras da E2 valem sem mudança (RN-005 e RN-006 da E2) |
| Sentido pretendido que o enriquecimento não consegue associar | O termo é processado normalmente, sem destaque de sentido |

## 8. Fora do Escopo

- Frases inteiras e a extração de termos delas.
- Sugerir ou pedir frase de contexto. Quem quiser uma captura o termo de novo, com a frase.
- Português na importação em lista.
- Editar a sugestão antes de salvar.
- Botão para pedir outras sugestões: basta mudar o texto.
- Áudio na sugestão; ele chega com o enriquecimento.
- Acrescentar um sentido pretendido a um termo que já existe (RN-006).
- Histórico de buscas.
- Escrever em outro idioma que não o português.

## 9. Premissas e Dependências

- Vale para inglês e coreano, com regras próprias por idioma na instrução à IA.
- O provedor, o modelo e os preços são os já configurados.
- Telas aprovadas em 2026-12-30: quadros interativos `CapturarPt` e `DesktopCapturarPt` do canvas dos [mockups](../redesign/mockups.md). As mensagens de frase inteira e de IA em pausa seguem o mesmo formato dos avisos desenhados.
- Entrega em um único PR, que termina em deploy.

## 10. Critérios de Aceite

1. "bom dia", em coreano, traz uma sugestão, 안녕하세요, com explicação e romanização, sem 안녕 nem 좋은 아침이에요 como opção.
2. "manga", em inglês, traz *mango* e *sleeve*, cada uma com a sua distinção.
3. Salvar cria o termo com um toque, volta à captura vazia e mostra a confirmação com "Ver termo".
4. Um termo salvo a partir de "margem do rio" (*bank*) tem esse sentido destacado no verso do cartão, e os outros sentidos continuam no termo.
5. Reprocessar o termo mantém o sentido pretendido.
6. A aba Origem mostra o que o usuário escreveu.
7. Uma sugestão que já é um termo do usuário mostra "Ver termo" e não grava nada.
8. Com o limite de IA atingido, a busca é recusada com a mensagem certa, e a captura no idioma continua funcionando.
9. Falha da IA mantém o texto e permite tentar de novo.
10. O texto em português não aparece nos logs nem no Sentry.

## 11. Questões em Aberto

Nenhuma de produto. Ficam para o blueprint: o tempo limite e as tentativas da busca (RN-009) e a forma de levar o sentido pretendido ao enriquecimento e à escolha da frase do cartão (RN-005).
