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
