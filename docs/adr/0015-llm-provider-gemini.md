# 0015 — Gemini como provedor de LLM

- **Status:** Aceita
- **Data:** 2026-12-04

## Contexto

O enriquecimento (F-02) e as frases de exemplo (F-03) precisam de um LLM com saída estruturada (JSON Schema), barato o bastante para centenas de termos por mês e com qualidade suficiente para sentidos, IPA, registro, colocações e traduções em pt-BR. O overview deixava em aberto (§15, q5) o provedor e o modelo.

O blueprint da E2 previa comparar 2 ou 3 provedores com cerca de 20 termos reais. O usuário preferiu começar pelo modelo mais barato do Gemini e acompanhar a qualidade no uso.

## Decisão

- **Provedor:** Google Gemini, pelo SDK oficial `google-genai`, usado só no adapter `adapters/llm/gemini.py`, atrás do port `LLMProvider`.
- **Pagamento:** pago por uso (faturamento do Cloud com pré-pagamento mínimo de US$ 5), sem assinatura. No plano pago, os dados não são usados para treino.
- **Modelo:** `gemini-3.5-flash-lite` (US$ 0,30 por 1M tokens de entrada e US$ 2,50 de saída; raciocínio `minimal`). O `gemini-2.5-flash-lite`, previsto no blueprint, responde 404 para contas novas. Custo medido: cerca de US$ 0,0016 a 0,0018 por termo, 2 a 3 s.
- **Modelo e preços em variáveis de ambiente** (`LLM_MODEL`, `LLM_INPUT_USD_PER_MTOK`, `LLM_OUTPUT_USD_PER_MTOK`). O custo de cada chamada é estimado com esses preços e gravado em `provider_call_logs`; é a base do limite diário em US$.
- **Sem comparação formal entre provedores.** A qualidade é acompanhada no uso; uma troca futura é uma nova implementação do port, sem mudar o processamento.
- **Duas camadas de proteção de custo:** o limite diário do app (tela de configurações, padrão US$ 0,50) e o limite mensal de gasto no AI Studio.

## Consequências

- Trocar de modelo exige atualizar juntos `LLM_MODEL` e os preços; preços errados distorcem o limite diário. Uma tabela de modelos no banco fica adiada até haver vários modelos por operação ou uma tela de escolha.
- O schema enviado ao Gemini é uma versão simplificada do schema Pydantic (sem `$ref` e sem `null`); a validação completa continua no domínio, com uma retentativa que devolve o erro à IA.
- Os testes automatizados nunca chamam o Gemini: o processamento usa `FakeLLMProvider` e o adapter é testado com o cliente do SDK simulado.
- Dependência de um único provedor: indisponibilidade ou mudança de preço afeta o enriquecimento. Os termos esperam na fila e falhas transitórias são retentadas, então a captura não é afetada.

## Atualização (E5, 2026-12-09)

A avaliação das frases da prática (F-20) usa o mesmo provedor e o mesmo modelo, chamada pela `api` na requisição (ADR 0014):

- **Operações** `evaluate_sentence` e `evaluate_sentence_repair` em `provider_call_logs`, com `term_id` nulo e um `processing_id` por envio. O custo entra no **mesmo limite diário** do enriquecimento, sem limite próprio, e fica fora do custo médio por termo.
- **Mesmo `LLM_MODEL`, temperatura e preços**, com raciocínio próprio (`PRACTICE_LLM_THINKING_LEVEL`, padrão `minimal`), para ajustar a qualidade da avaliação sem mexer no enriquecimento.
- **No máximo 2 chamadas por envio**, cada uma com 15 s de tempo limite (`PRACTICE_LLM_TIMEOUT_SECONDS`): falha transitória → uma retentativa depois de 1 s; resposta inválida → uma chamada de correção com o erro (como o reparo da E2); erro de configuração ou tentativas esgotadas → "Não foi possível avaliar agora". Espera máxima de ~31 s.
- **Prompt versionado** (`evaluate_sentence.v1`), com o texto do usuário delimitado como dado; a resposta é validada contra o schema do domínio (mesmo helper de schema simplificado do enriquecimento).
- A chave passa a ser montada também na `api`, que é a parte exposta; continua em `/run/secrets`, nunca em logs nem respostas. Custo medido de ~US$ 0,001 a 0,002 por envio.

## Atualização (F-21, 2026-12-10)

Com vários idiomas de estudo ([ADR 0019](0019-study-languages-as-courses.md)), o mesmo provedor e o mesmo modelo atendem o inglês e o coreano; mudam os prompts:

- **Prompt por idioma:** um arquivo base com as regras comuns e uma seção por idioma, montados na chamada. Enriquecimento: `enrich_term_v4.md` + `enrich_term_v4.en.md` / `.ko.md`; avaliação da prática: `evaluate_sentence_v2.md` + `evaluate_sentence_v2.en.md` / `.ko.md`. A versão gravada em `term_enrichments.prompt_version` e em `provider_call_logs` inclui o idioma (`enrich_term.v4.ko`, `evaluate_sentence.v2.en`).
- **Schema por idioma:** a validação usa o modelo Pydantic do idioma do termo (base comum + campos específicos), e o schema simplificado enviado ao Gemini sai do mesmo modelo. Validações locais novas: a forma usada em cada frase de exemplo aparece literalmente na frase (`used_form`), e um termo sem Hangul no coreano não pode voltar reconhecido (a IA tenderia a "corrigir" `apple` para a tradução `사과`).
- **Definição em pt-BR:** cada sentido traz `definition` no idioma estudado e `definition_pt`; quem está em A1/A2 vê a de pt-BR.
- **Avaliação do coreano:** a seção do coreano exige Hangul e o registro polido (해요체); uma frase romanizada recebe o pedido para reescrever em Hangul.
- **Qualidade conferida antes de fechar o prompt:** 4 termos coreanos reais (`안녕하세요`, `남자친구`, `친구`, `친절`) avaliados pela usuária do coreano (critério 2 do FRD), sem ajuste no prompt. Custo medido: ~US$ 0,0015 por termo coreano (2,5 s), contra ~US$ 0,0018 do inglês.

## Atualização (F-08, 2026-12-16)

O material da escada de exercícios usa o mesmo provedor e o mesmo modelo, chamado pelo worker (ADR 0014):

- **Operações** `distractors`, `distractors_repair`, `gap_sentence` e `gap_sentence_repair` em `provider_call_logs`. O custo entra no mesmo limite diário; uma resposta inválida recebe uma chamada de correção com o erro, como no enriquecimento.
- **Prompts por idioma** (`distractors_v1.md`, `gap_sentence_v1.md` + `.en.md` / `.ko.md`), com versão gravada no material (`distractors.v1.en`, `gap_sentence.v1.ko`).
- **Validação local** além do schema: distratores distintos, curtos (uma alternativa, sem vírgula) e que não são tradução do termo; frase de lacuna com as partes localizadas em ordem na frase, sem cobrir a frase inteira, sem repetir frases do cartão, com a forma de dicionário igual ao termo. No coreano, cada palavra das partes precisa começar pela consoante inicial de uma palavra do termo (barra sinônimos e advérbios dentro da lacuna, aceita radicais irregulares); no inglês, a última palavra de uma expressão precisa estar nas partes.
- **Qualidade conferida com amostras** (11 termos, 6 em inglês e 5 em coreano, 3 frases cada), com dois ajustes de prompt antes de fechar. Custo medido: ~US$ 0,0002 por conjunto de distratores e ~US$ 0,0005 por frase de lacuna.

## Atualização (F-22, 2026-12-28)

O limite diário sai da tela de configurações e passa a ser definido pelo operador, com padrão de US$ 0,20 para contas novas, e surge um limite mensal global ([ADR 0024](0024-ai-spending-limits.md)). O limite do AI Studio continua como última proteção.

## Atualização (F-24, captura em português, 2026-12-30)

A captura escrevendo em português usa o mesmo provedor e o mesmo modelo ([blueprint](../portuguese-capture/blueprint-portuguese-capture.md)):

- **Busca na `api`** (ADR 0014), com as operações `suggest_term` e `suggest_term_repair` em `provider_call_logs`, `term_id` nulo, o custo nos mesmos limites e só o código do erro gravado, para o texto digitado não entrar pela mensagem do provedor.
- **No máximo 2 chamadas de 12 s** (`SUGGESTION_LLM_TIMEOUT_SECONDS`), com 1 s de espera antes da nova tentativa e raciocínio `SUGGESTION_LLM_THINKING_LEVEL` (padrão `minimal`). No app, o limite dessa rota é de 40 s.
- **Prompt versionado por idioma** (`suggest_term.v1.en` / `.ko`), com o texto delimitado como dado. Campos que não se aplicam são omitidos, porque o schema simplificado não aceita `null`.
- **Seção condicional no enriquecimento:** só quando há ocorrência com texto em português, o prompt v5 ganha `enrich_term_v5.intent.md` e a versão gravada vira `enrich_term.v5.<idioma>.intent1`. Sem ele, o prompt continua idêntico, e nenhum termo existente precisa ser reprocessado.
- **Qualidade e custo medidos** com o modelo real: busca com mediana de ~0,9 s e cerca de US$ 0,0006 por chamada em média (280 chamadas, US$ 0,159, incluindo enriquecimentos de teste).
