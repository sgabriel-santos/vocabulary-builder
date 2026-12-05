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
