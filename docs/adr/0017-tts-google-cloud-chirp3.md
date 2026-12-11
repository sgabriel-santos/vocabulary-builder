# 0017 — Google Cloud Text-to-Speech (Chirp 3 HD) para o áudio

- **Status:** Aceita
- **Data:** 2026-12-07

## Contexto

A E4 (F-11) dá áudio ao termo e a cada frase (contexto, exemplos da IA e frases próprias). O usuário aprende com vídeos e exige voz **natural**, de sotaque americano; vozes de aspecto robótico não servem (FRD, RN-003). O volume é pequeno: um backlog de ~390 termos (~3.000 textos) e poucos termos por dia.

O FRD pedia amostras reais de 2 ou 3 serviços para o usuário ouvir e escolher, e comparação de custo.

## Decisão

- **Serviço:** Google Cloud Text-to-Speech, REST `v1/text:synthesize`, MP3, voz **`en-US-Chirp3-HD-Achird`** (masculina), isolado no adapter `adapters/tts/google_cloud.py`, atrás do port `TTSProvider`.
- **Escolha pelo usuário:** ouviu Gemini 3.8 Flash e Flash-Lite TTS, Chirp 3 HD (Kore, Charon e as 16 vozes masculinas `en-US`) e Neural2 (F, J). Achou o Gemini mais natural, mas escolheu o Chirp 3 HD pelo custo.
- **Custo:** US$ 30 por 1M de caracteres, com **franquia de 1M de caracteres por mês por conta de faturamento** (SKU `F977-2280-6F1B`, `aggregationLevel: ACCOUNT`, `aggregationInterval: MONTHLY`, confirmado no Cloud Billing Catalog em 2026-12-07). O uso previsto cabe na franquia.
- **Custo real registrado:** cada chamada vai para `provider_call_logs` (`operation = synthesize_speech`, `input_characters`) com custo zero dentro da franquia e preço de tabela acima. O custo entra no mesmo limite diário do enriquecimento (ADR 0015).
- **Trava mensal:** com `TTS_STOP_AT_FREE_TIER=true` (padrão), o worker não começa nenhuma síntese depois de `TTS_FREE_CHARS_PER_MONTH` caracteres no mês de Brasília (900 mil: folga para a diferença entre o mês do Google e o de Brasília e para outro uso na mesma conta).
- **Autenticação por service account** (JSON em `/run/secrets/gcp_tts_credentials`, só no worker). O Cloud TTS recusa chave de API (`CREDENTIALS_MISSING`). A conta não precisa de papel IAM; basta a API ativada no projeto (o mesmo do Gemini).
- **Geração automática no worker**, depois do enriquecimento, e não no primeiro toque: com este volume as duas custam zero, e a sob demanda poria o TTS no caminho da requisição e perderia a resposta instantânea na revisão.
- **Voz fixa** em `TTS_VOICE`, configuração do operador, sem opção na interface (q7). O áudio é identificado por usuário, voz e texto: trocar a voz regera todos os áudios.
- Voz, idioma, preço, franquia, trava, timeout e esperas em variáveis de ambiente (`.env.example`).

## Alternativas consideradas

- **Gemini 3.8 Flash-Lite TTS** (Interactions API): a voz mais natural na avaliação do usuário. Sem franquia no plano pago; US$ 6 por 1M de tokens de áudio até o fim de 2026 e US$ 12 a partir de 2027 (o Flash custa o triplo). Devolve WAV, que exigiria conversão. Fica como outro adapter do mesmo port, se a qualidade da voz passar a pesar mais que o custo.
- **Neural2** (mesmo serviço, US$ 16 por 1M, 1M grátis por mês): listado como legado na documentação e menos natural nas amostras.
- **Geração sob demanda** (no primeiro toque, com cache): evolução possível se o app tiver muitos usuários e gerar tudo antes deixar de compensar.

## Consequências

- Custo real zero no uso previsto; acima da trava, os áudios esperam o mês seguinte em vez de gerar cobrança.
- A franquia é da conta de faturamento: a trava conta só as chamadas do app. Outro uso de Chirp 3 HD na mesma conta consome a mesma franquia.
- O Google pode mudar preço ou franquia; os valores ficam em variáveis de ambiente. Um alerta de orçamento no console é proteção opcional.
- Um segredo a mais no worker. Sem ele (ou com credencial inválida), só a fila de áudio pausa, por 10 min a cada erro de configuração; o enriquecimento segue.
- Trocar a voz descarta os áudios da voz antiga e regera tudo (~176 caracteres por termo). Manter os antigos durante a troca está em [`ideas.md`, I-06](../ideas.md#i-06--troca-da-voz-do-áudio).
- Os testes automatizados nunca chamam o serviço: `FakeTTSProvider` nos casos de uso e `httpx.MockTransport` com credencial simulada no adapter.

## Atualização (E5, 2026-12-09)

A versão sugerida da prática de frases (F-20) precisa tocar logo depois da avaliação, sem esperar o backlog do worker. Por isso a `api` também sintetiza:

- **Na mesma requisição do envio**, uma única tentativa com tempo limite de 8 s (`PRACTICE_TTS_TIMEOUT_SECONDS`), com a mesma voz, o mesmo custo real em `provider_call_logs`, a mesma trava mensal e o mesmo limite diário. A espera do usuário cresce ~1 s; no caso comum, a resposta já traz o áudio pronto, sem polling.
- **Fallback no worker:** se a síntese falhar ou a trava e o limite impedirem, o clip fica `pending` na fila de áudio (ADR 0014) e a tela consulta até ficar pronto; "Gerar áudio de novo" continua valendo.
- A credencial é montada também na `api`. Sem ela, a prática funciona e o áudio da versão sugerida fica com o worker.
- Textos iguais compartilham o áudio: uma frase sugerida igual a uma frase de exemplo usa o mesmo clip.

## Atualização (F-21, 2026-12-10)

Com vários idiomas de estudo ([ADR 0019](0019-study-languages-as-courses.md)), cada idioma tem a sua voz, no mesmo serviço e na mesma franquia mensal (a franquia é por SKU, compartilhada entre idiomas):

- **Variáveis:** `TTS_VOICE_EN` (`en-US-Chirp3-HD-Achird`, a de antes) e `TTS_VOICE_KO` (**`ko-KR-Chirp3-HD-Achernar`**, feminina, escolhida pelo usuário ouvindo amostras das 30 vozes Chirp 3 HD em coreano). Saem `TTS_VOICE` e `TTS_LANGUAGE_CODE`: o código do idioma vem do nome da voz (`ko-KR-…` → `ko-KR`).
- **Port:** `TTSProvider.synthesize(text, voice)`. A identidade do áudio já incluía a voz, então os áudios de cada idioma ficam separados sem coluna nova; trocar a voz de um idioma regera só os áudios dele.
- **Voz não configurada** (`TTS_VOICE_KO=` vazio): os textos daquele idioma não entram na fila e aparecem como "falhou", sem "Gerar de novo"; os outros idiomas seguem. Um nome de voz inválido continua sendo erro de configuração (pausa a fila de áudio).
