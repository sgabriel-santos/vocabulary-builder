# 0019 — Idiomas de estudo como cursos

- **Status:** Aceita
- **Data:** 2026-12-10

## Contexto

Até a E5, o app supunha um falante de português aprendendo inglês: o prompt do enriquecimento, a voz do TTS, os campos do payload (`ipa_us`, `inflections`, `definition_en`) e as configurações de nível e limites eram do inglês. A F-21 ([FRD](../multi-language/frd-multi-language.md)) traz o coreano, para uma segunda usuária, iniciante, usar o app e dar feedback. O app precisa ficar pronto para outros idiomas sem mudar as telas nem o modelo a cada um.

## Decisão

- **Idioma como curso.** O usuário adiciona idiomas ao perfil e escolhe um **idioma ativo** num seletor; lista, captura, revisão, prática e contadores mostram só esse idioma. O idioma nativo continua fixo em pt-BR.
- **Tabela `user_languages`** (PK `user_id, language`) com nível CEFR, novos/dia, revisões/dia e `active`. Um índice único parcial (`user_id WHERE active`) garante no máximo um ativo; a migração e a CLI garantem pelo menos um. Retenção desejada e limiares de domínio continuam globais em `user_settings`.
- **Idioma no termo e na rodada.** Colunas `terms.language` (a unicidade passa a ser `user_id, language, normalized_text`) e `practice_rounds.language`. Cartões, registros de revisão, ocorrências e áudios herdam o idioma do termo. Ações sobre um item (nota, desfazer, edição, reprocessamento) usam o idioma do item; listas, captura e contadores usam o idioma ativo no servidor no momento da requisição.
- **Registro de idiomas no domínio** (`domain/languages.py`): código, nome em pt-BR, campo de pronúncia. Nesta entrega, `en` e `ko`.
- **Payload por idioma.** Base comum para todos (sentidos com `definition` no idioma estudado e `definition_pt`, tradução, registro, colocações, frases com `used_form`) e campos específicos: inglês `ipa_us` e `inflections`; coreano `romanization`, `speech_forms` (formas por nível de fala; até 2026-12, `conjugations`) e `speech_level`. A API expõe um `pronunciation` genérico e calcula a definição exibida pelo nível do idioma (A1/A2 veem pt-BR).
- **Prompts por idioma:** um arquivo base e uma seção por idioma, com versão gravada por idioma (`enrich_term.v4.en`, `enrich_term.v4.ko`, `evaluate_sentence.v2.en`, `evaluate_sentence.v2.ko`); ver a atualização do [ADR 0015](0015-llm-provider-gemini.md).
- **Voz por idioma:** `TTS_VOICE_EN` e `TTS_VOICE_KO`; ver a atualização do [ADR 0017](0017-tts-google-cloud-chirp3.md).
- **Migração não compatível com a versão anterior** (escolha do usuário): as migrações `0007` a `0009` copiam os dados atuais para o inglês, movem nível e limites de `user_settings` para `user_languages` e renomeiam `definition_en` para `definition` no JSONB. O rollback desta entrega exige `alembic downgrade 0006` antes da imagem anterior, e o downgrade apaga os dados do coreano.

## Alternativas consideradas

- **Uma conta por idioma:** sem mudança no modelo, mas com login separado e configurações duplicadas; não serve para quem estuda dois idiomas.
- **Idioma ativo no navegador** (`localStorage` ou parâmetro de URL): cada aparelho teria o seu, e a troca no celular não refletiria no desktop (critério 4 do FRD).
- **Colunas por idioma em `term_enrichments`:** consultas mais simples, mas cada idioma novo exigiria migração; o payload já é JSONB validado pelo domínio.
- **Migração compatível (expand/contract):** manteria a versão anterior funcionando durante o deploy, ao custo de mais duas entregas para remover as colunas antigas. Com um único operador e backup diário, não compensou ([ADR 0011](0011-ci-cd-auto-deploy-with-rollback.md)).

## Consequências

- **Idioma novo** = registro em `domain/languages.py`, modelo Pydantic dos campos específicos, seção do prompt do enriquecimento e da avaliação, voz, bandeira e componente de campos no frontend. Telas, rotas e tabelas não mudam.
- **Funcionalidades futuras** (lacuna, múltipla escolha, pronúncia, palavras frequentes, diário) consideram o idioma do termo desde o FRD.
- **Mais de um usuário de verdade.** A segunda usuária tem conta própria; a suíte de isolamento (`tests/api/test_isolation.py`) confere que nenhuma rota devolve ou altera dados de outro usuário e falha quando uma rota nova não tem sonda.
- **Unicode:** textos do usuário são normalizados em NFC (o teclado coreano pode mandar jamo decompostos), e os formulários ignoram o Enter durante a composição do teclado (IME).
- **Rollback mais caro:** voltar para a versão anterior perde os termos e as rodadas em coreano; fazer backup antes do deploy desta entrega.
