# Vocabulary Builder — Documento de Visão e Especificação Inicial

> **Propósito deste documento:** servir como fonte única de contexto de alto nível para agentes de IA (e humanos) que vão participar do desenvolvimento. Ele descreve o problema, os objetivos, o escopo funcional, as decisões técnicas já tomadas, o modelo de domínio proposto, o roadmap e as questões em aberto.
>
> **Status:** MVP concluído (2026-12-23); próximo ciclo: beta fechado.
> **Versão do documento:** 1.12 — MVP encerrado: F-14 (exportação) removida, F-16 e a versão inicial da F-19 fora do roadmap (I-14), F-22 a F-24 criadas e roadmap refeito em ciclos (§3, §4, §5, §14). A 1.11 registrou a repaginação concluída, com as telas em produção (§5 F-12 e F-21, §13). A 1.10 registrou a repaginação e a parte inicial da F-12: ofensiva, meta do dia, contagens por estado e % de acertos (§5 F-12, §9.2, §10.5, §13, §14), com a decisão no [ADR 0020](adr/0020-study-days-recorded.md), e o nome provisório Nexo.
> **Nome do app:** **Nexo**, provisório ([identidade](redesign/identity.md)); aparece na interface desde a repaginação. O endereço de produção é `nexo.gbs-software.com.br`. Repositório, pacotes e banco continuam "Vocabulary Builder".
> **Idioma do código:** inglês (nomes de variáveis, classes, tabelas, endpoints, commits). **Idioma da documentação e da interface:** português (pt-BR), com o conteúdo de estudo no idioma estudado (inglês ou coreano, F-21).

---

## Sumário

1. [Contexto e problema](#1-contexto-e-problema)
2. [Visão do produto](#2-visão-do-produto)
3. [Público-alvo e premissas](#3-público-alvo-e-premissas)
4. [Princípios de design](#4-princípios-de-design)
5. [Escopo funcional](#5-escopo-funcional)
6. [Requisitos não funcionais](#6-requisitos-não-funcionais)
7. [Stack tecnológica](#7-stack-tecnológica)
8. [Arquitetura](#8-arquitetura)
9. [Modelo de domínio](#9-modelo-de-domínio)
10. [Repetição espaçada (FSRS)](#10-repetição-espaçada-fsrs)
11. [Integração com IA](#11-integração-com-ia)
12. [Pipeline de áudio e pronúncia](#12-pipeline-de-áudio-e-pronúncia)
13. [API (rascunho)](#13-api-rascunho)
14. [Roadmap por fases](#14-roadmap-por-fases)
15. [Questões em aberto](#15-questões-em-aberto)
16. [Riscos e cuidados](#16-riscos-e-cuidados)
17. [Diretrizes para agentes de IA](#17-diretrizes-para-agentes-de-ia)
18. [Glossário](#18-glossário)

---

## 1. Contexto e problema

O usuário (único usuário do sistema, ver seção 3) está praticando inglês assistindo a vídeos e encontra com frequência palavras e expressões que não conhece. Hoje ele anota esses termos manualmente, mas **não faz nada sistemático com eles depois**. As anotações ficam paradas e o vocabulário não é consolidado.

Problemas concretos:

- Palavras anotadas soltas perdem o contexto em que foram encontradas.
- Não há um processo de revisão, então a maioria das palavras é esquecida.
- Não há distinção entre palavras já dominadas e palavras que exigem mais prática.
- Não há prática de pronúncia nem feedback sobre a própria fala.
- Buscar significados, exemplos, imagens e vídeos para cada palavra manualmente é trabalhoso demais para virar hábito.
- Não há um ponto de partida para quando ainda não existe uma lista própria de palavras.
- Não há prática de produção livre (escrever e falar sem roteiro) nem uma forma de medir a evolução ao longo do tempo.

Desde a F-21, o mesmo problema vale para outros idiomas: uma segunda usuária, falante de português e iniciante em coreano, usa o app com conta própria.

## 2. Visão do produto

Um aplicativo web (instalável no celular como PWA) onde o usuário **joga palavras e termos com o mínimo de atrito** e o sistema **cuida de todo o resto**:

1. Coleta as palavras/termos (com o contexto em que foram encontrados, quando disponível).
2. Usa IA para entender e enriquecer cada termo (significados, pronúncia, registro, colocações, tradução de apoio).
3. Gera frases de exemplo adequadas ao nível e aos interesses do usuário.
4. Gera imagens ou mnemônicas para associação.
5. Encontra/vincula trechos de vídeo em que o termo é falado.
6. Agenda revisões com repetição espaçada.
7. Classifica cada termo de acordo com o desempenho do usuário (termos errados aparecem mais; termos dominados aparecem menos).
8. Permite praticar a pronúncia: o usuário grava sua fala, a IA avalia inteligibilidade e erros de pronúncia, e o usuário pode ouvir a própria gravação e compará-la com uma referência.
9. Transforma vídeos (upload ou YouTube) em material de prática: modos de assistir com pausa para repetição, ditado e avaliação de pronúncia, além de extrair automaticamente termos adequados ao nível do usuário.
10. Oferece um diário em inglês (texto ou áudio) com avaliação e sugestões de melhoria, usado também para medir a evolução do usuário ao longo dos meses.

**Frase-resumo:** "Anote a palavra uma vez; o app transforma em vocabulário ativo."

**Idiomas (F-21):** o app ensina idiomas, inglês primeiro. Cada idioma em estudo é um **curso**: o usuário escolhe o idioma ativo num seletor, e lista, captura, revisão e prática mostram só esse idioma. Nesta versão, inglês e coreano; o idioma nativo continua pt-BR. As descrições deste documento usam o inglês como exemplo; as funcionalidades valem para o idioma do termo ([ADR 0019](adr/0019-study-languages-as-courses.md)).

## 3. Público-alvo e premissas

- **Uso pessoal, poucos usuários.** Começou single-user; desde a F-21 há uma segunda usuária, com conta própria criada pela CLI e dados isolados (suíte de isolamento, [ADR 0019](adr/0019-study-languages-as-courses.md)). Não é um produto comercial neste momento. O próximo passo é um **beta fechado, só por convite** (F-22), para testar com outras pessoas; uma versão comercial é possibilidade futura, não decisão.
- **Projeto pessoal, não acadêmico.** Apesar de o repositório ficar numa pasta `FIAP/`, este **não** é um trabalho da FIAP nem tem avaliação. O objetivo é o aprendizado de idiomas do próprio usuário (inglês) e da segunda usuária (coreano). Decisões de arquitetura e infraestrutura se justificam pelo uso real, não por demonstrar padrões.
- O usuário é falante nativo de português (pt-BR), aprendendo inglês, com nível intermediário (premissa; ver questões em aberto).
- A segunda usuária (F-21) é falante nativa de português, iniciante em coreano; lê Hangul e digita com o teclado coreano do celular.
- O usuário é desenvolvedor fullstack experiente (foco em backend, experiência como tech lead). O projeto também pode servir como ambiente de aprendizado e experimentação.
- Consequências da premissa single-user:
  - Autenticação simples é suficiente (ver seção 6), mas o modelo de dados deve conter `user_id` para não bloquear multiusuário no futuro.
  - Custos de API devem caber em camadas gratuitas ou em poucos dólares por mês.
  - Não há necessidade de escala horizontal, filas distribuídas robustas ou SEO.

## 4. Princípios de design

1. **Contexto acima da palavra isolada.** Sempre que possível, guardar a frase original e a fonte (vídeo + minuto). O contexto melhora a memorização e permite que a IA desambigue o sentido correto.
2. **Captura sem atrito.** Adicionar uma palavra deve levar segundos. Enriquecimento é assíncrono; o usuário nunca espera a IA para continuar.
3. **Revisões curtas e diárias.** Melhor 10 minutos todo dia do que 1 hora esporádica. Limites diários configuráveis.
4. **Significado e pronúncia são habilidades separadas.** Cada uma tem seu próprio agendamento de revisão.
5. **Progressão de dificuldade.** Do reconhecimento passivo até a produção ativa (escrever e falar).
6. **Não reinventar o que já existe.** Usar FSRS pronto, APIs especializadas de pronúncia, serviços existentes de busca de vídeo quando fizer sentido.
7. **Dados sob controle do usuário.** Cada pessoa pode excluir a própria conta e os dados (F-22). A exportação pelo app (F-14) foi removida do escopo; um pedido de cópia dos dados é atendido manualmente.
8. **Determinismo onde importa.** O agendamento (FSRS) é determinístico e auditável; a IA enriquece e dá feedback, mas não decide o agendamento.
9. **Um único modelo do aprendiz.** Todas as funcionalidades consultam e alimentam a mesma representação do que o usuário sabe (F-19): palavras conhecidas, faixa de frequência, nível estimado e padrões de erro.
10. **Régua constante para medir evolução.** Dados originais (textos e áudios) são sempre preservados; cada avaliação registra modelo, versão do prompt e versão das métricas; comparações ao longo do tempo reavaliam os dados antigos com o mesmo avaliador atual.

## 5. Escopo funcional

As funcionalidades estão identificadas por código (`F-xx`) para referência em tarefas, issues e commits. A fase de cada uma está na seção 14.

### F-01 — Captura de termos

- Entrada rápida de um termo individual com campos:
  - `term` (obrigatório): palavra, phrasal verb, expressão, idiom.
  - `context_sentence` (opcional, incentivado): frase em que o termo apareceu.
  - `source_url` (opcional): link do vídeo/página.
  - `source_timestamp` (opcional): minuto/segundo no vídeo.
  - `notes` (opcional): observações livres do usuário.
- **Importação em lote:** colar uma lista (um termo por linha, com suporte opcional ao formato `termo | frase de contexto`), com um link de origem opcional comum a todo o lote (sem timestamp, já que cada termo aparece num momento diferente). Cada linha vira um termo pendente de enriquecimento.
- **Deduplicação:** se o termo (forma canônica) já existir, o novo contexto é adicionado como nova ocorrência do termo existente, em vez de criar duplicata.
- **Futuro (fase posterior):**
  - Web Share Target da PWA (compartilhar texto de outro app do celular para o app).
  - Extensão de navegador para YouTube: clicar numa palavra da legenda salva termo, frase e timestamp automaticamente.

### F-02 — Enriquecimento por IA

Ao ser criado, cada termo entra em uma fila de enriquecimento assíncrono. A IA (LLM) deve retornar um objeto estruturado (ver seção 11.2) contendo:

- **Forma canônica / lema** (ex.: "gave up" → "give up"), mantendo a forma original na ocorrência.
- **Tipo do termo:** palavra, phrasal verb, idiom, collocation, gíria, sigla etc.
- **Classe gramatical.**
- **Significado no contexto em que foi encontrado** (quando houver frase de contexto), em inglês simples.
- **Outros significados comuns** (limitados, priorizados por frequência).
- **Tradução de apoio** para pt-BR (não deve ser o foco principal da revisão).
- **Tradução das frases de contexto** para pt-BR, numa etapa própria do worker, separada do enriquecimento: vale para as frases novas, as existentes e as editadas, e aparece no verso do cartão e na aba Origem ([FRD](context-translation/frd-context-translation.md)).
- **Pronúncia:** transcrição IPA (variante americana como padrão; ver questões em aberto).
- **Registro:** formal, neutro, informal, gíria, ofensivo, técnico.
- **Colocações comuns.**
- **Sinônimos e antônimos** relevantes.
- **Confusões comuns** (ex.: affect × effect; falsos cognatos com o português).
- **Nível CEFR estimado** (A1–C2) e frequência aproximada de uso.
- **Flag de "imaginabilidade"**: indica se o termo é concreto o suficiente para gerar uma boa imagem (usado em F-04).

O usuário pode editar qualquer campo e pedir para reprocessar o enriquecimento.

### F-03 — Geração de frases de exemplo

- 3 a 5 frases por termo, geradas pela IA, com:
  - vocabulário de apoio compatível com o nível do usuário;
  - preferência por temas de interesse do usuário (configurável em perfil, ex.: tecnologia, desenvolvimento de software);
  - variedade de usos (sentidos e estruturas diferentes);
  - tradução opcional para pt-BR (oculta por padrão na revisão).
- Frases são armazenadas e reaproveitadas, mas exercícios de lacuna (F-08) podem gerar **frases novas sob demanda** (na F-08, geradas antes pelo worker, quando o cartão chega à lacuna) para evitar que o usuário decore a frase em vez da palavra.
- Cada frase deve ter áudio gerado via TTS (ver F-11).

### F-04 — Imagens e mnemônicas

- Se o termo for "imaginável" (flag de F-02), gerar uma imagem via API de geração de imagem a partir de um prompt construído pela IA.
- Se não for (ex.: "nevertheless", "albeit"), gerar uma **mnemônica textual** ou uma mini-cena memorável descrita em texto.
- O usuário pode regenerar a imagem, remover ou subir uma imagem própria.
- Imagens são armazenadas em object storage (ver seção 8).

### F-05 — Vídeos curtos com o termo

Abordagem em camadas, da mais simples à mais complexa:

1. **Vídeo de origem:** se a ocorrência tiver `source_url` + `source_timestamp`, exibir link/embed abrindo no momento exato. Esse é o vídeo de maior valor, pois é onde o usuário encontrou o termo.
2. **Links externos:** gerar links para serviços de busca de pronúncia em vídeo (ex.: YouGlish, PlayPhrase.me) com o termo pré-preenchido.
3. **Vídeos do Estúdio de vídeo (F-17):** se o termo aparece em algum vídeo já processado pelo usuário, exibir o segmento correspondente com timestamp.
4. **Futuro / pesquisa:** índice próprio de legendas de vídeos de terceiros para embutir trechos. Requer avaliação de termos de uso (ex.: YouTube) e custo de manutenção antes de qualquer implementação.

### F-06 — Repetição espaçada

- Agendamento com o algoritmo **FSRS** (ver seção 10).
- Cada termo gera **cartões** independentes por habilidade (ver F-09 e seção 9):
  - cartão de **significado** (meaning);
  - cartão de **pronúncia** (pronunciation).
- Além dos cartões de termos, **padrões de erro recorrentes** detectados no diário (F-18) podem gerar cartões de **correção** (error_correction), após confirmação do usuário.
- Sessão diária de revisão com:
  - cartões vencidos (due) priorizados;
  - limite diário de cartões novos e de revisões (configurável);
  - meta de duração (ex.: 10 minutos), configurável.
- O usuário avalia cada resposta em 4 níveis (Again, Hard, Good, Easy), ou o sistema infere a nota automaticamente em exercícios objetivos (ex.: lacuna correta/incorreta; nota de pronúncia).

### F-07 — Classificação por domínio

Cada cartão possui um estado de domínio derivado dos dados do FSRS e do histórico de revisões:

| Estado | Descrição |
|---|---|
| `new` | Ainda não revisado. |
| `learning` | Em aprendizado inicial (intervalos curtos). |
| `review` | Em revisão regular com intervalos crescentes. |
| `mastered` | Estabilidade acima de um limiar configurável (ex.: intervalo ≥ 60 dias). Aparece raramente. |
| `leech` | "Problemático": número de lapsos (erros após já ter aprendido) acima de um limiar (ex.: ≥ 5). |

- `mastered` e `leech` são **classificações de aplicação**, não estados nativos do FSRS.
- Cartões `leech` recebem tratamento especial: sugestão de nova imagem, novas frases, explicação alternativa da IA ou mnemônica nova.
- O usuário vê o estado de cada termo e pode filtrar a lista por estado.

### F-08 — Tipos de exercício (progressão)

Exercícios de **significado**, em ordem de dificuldade:

1. **Reconhecimento:** vê o termo (com frase de contexto) e tenta lembrar o significado; revela a resposta e se autoavalia.
2. **Escuta:** ouve a frase (TTS) sem texto e tenta entender; revela e se autoavalia.
3. **Lacuna (cloze):** completa uma frase nova (gerada sob demanda) com o termo correto. Correção automática, com tolerância a variações de flexão quando apropriado.
4. **Produção escrita:** escreve uma frase própria usando o termo; a IA avalia correção gramatical, uso adequado do termo e naturalidade, e devolve feedback em pt-BR.

Tipo adicional, **múltipla escolha** (incluído em 2026-12-08; posição na escada a definir com q9): vê o termo e escolhe o significado entre opções, em português ou em inglês conforme a dificuldade; nota automática, com peso menor que lembrar sem ajuda. Os distratores precisam ser plausíveis, mas claramente errados.

Regra de progressão (proposta inicial, ajustável): o tipo de exercício apresentado depende da estabilidade do cartão. Cartões novos começam em reconhecimento; à medida que a estabilidade cresce, passam a receber exercícios de níveis mais altos.

**Implementado (2026-12-16)**, sem a produção escrita, que a F-20 cobre ([FRD](exercise-ladder/frd-exercise-ladder.md)): a escada fica **dentro da revisão diária**, no mesmo cartão e no mesmo agendamento, e o degrau vem da estabilidade atual:

- **Degrau 1** (abaixo de 7 dias, e cartão novo): **múltipla escolha** com 4 opções em pt-BR (a primeira alternativa da tradução do sentido da frente e 3 distratores gerados pela IA). Nota sugerida: errou → Again; acertou → Hard (Good nos passos de aprendizado).
- **Degrau 2** (7 a 14 dias): **escuta** alternando com **reconhecimento**; autoavaliação.
- **Degrau 3** (14 dias ou mais; eram 21 até 2026-12-23): **lacuna** numa frase nova, com até 3 partes (o termo pode vir separado: *give it up*), tradução da frase, dica (primeira letra ou sílaba) e áudio da frase depois da resposta. Forma exata → Good; outra forma do termo ou um erro de digitação → Hard; com dica → Hard; errado → Again.
- Sem material pronto, o cartão cai no reconhecimento; um botão troca qualquer exercício para o reconhecimento, sem penalidade. A nota sugerida vem destacada e pode ser trocada.
- Distratores e frases de lacuna são gerados **antes, pelo worker**, só para os cartões no degrau certo; a resposta fica no servidor até o usuário responder. Limiares em `EXERCISE_TIER2_DAYS` e `EXERCISE_TIER3_DAYS`.

**Efeitos sonoros (2026-12-26)**, em marimba suave com um sino nos finais:

- **Acerto, erro e "quase"** só na múltipla escolha e na lacuna, que têm correção automática. Escuta e reconhecimento são autoavaliação: têm um toque curto ao dar a nota, **igual para as quatro**, para não premiar a nota alta nem punir o Again. Assim, cada cartão tem um som só.
- O tom sobe até o 3º acerto seguido e fica nele; errar ou quase acertar recomeça a sequência.
- **Fim da sessão normal:** a meta é a própria fila do dia, então terminar é batê-la. Toca a comemoração, com animação em sincronia: os números sobem do zero, o foguinho salta, confete e troféu. Uma vez por visita: desfazer e terminar de novo não a repete.
- **Fim dos extras** ("Continuar revisando"), com a meta já comemorada: um som mais curto, e só os números sobem. Com "reduzir movimento" no aparelho, a tela já aparece pronta.
- Os efeitos têm canal próprio: não interrompem a pronúncia, tocam mais baixo se ela estiver tocando, e a reprodução automática espera o efeito terminar.
- Ligados por padrão em todas as contas; a chave "Efeitos sonoros" fica em Configurações, no bloco Áudio.

### F-09 — Prática de pronúncia com avaliação por IA

- O usuário vê uma palavra ou frase e grava sua fala pelo microfone.
- O sistema avalia em dois aspectos:
  1. **Inteligibilidade:** a fala é compreensível? (via speech-to-text, comparando a transcrição com o texto esperado).
  2. **Precisão fonética:** notas por palavra e, se disponível, por fonema, além de fluência, completude e prosódia (via API especializada de avaliação de pronúncia).
- Um LLM transforma os resultados técnicos em **feedback didático em pt-BR**, com foco em erros típicos de falantes de português (ex.: "th", vogais longas × curtas, consoantes finais, "-ed" final).
- A interface destaca visualmente palavras/sons problemáticos.
- Progressão do conteúdo de pronúncia: palavra isolada → frase curta → frase longa.
- A nota de pronúncia alimenta o cartão de pronúncia no FSRS (mapeamento de nota → rating a definir; ver seção 12.4).
- **Referência de interface** (tela de resultado do app MEC Idiomas, vista pelo usuário em 2026-12-06): nota geral em destaque (0–100, com rótulo como "Excelente!"); a frase em blocos por palavra, coloridos pela nota de cada uma; um parágrafo de feedback em pt-BR apontando o som a melhorar; uma dica prática destacada (ex.: comparar a vogal com um som do português); botão "Continuar".

### F-10 — Gravação e reprodução da própria voz

- O usuário pode ouvir imediatamente a gravação que acabou de fazer.
- Comparação lado a lado: botão "ouvir referência" (TTS) e "ouvir minha gravação".
- Reprodução em velocidade reduzida (ex.: 0,75x) para ambos.
- **Modo shadowing:** toca a referência e, em seguida, inicia a gravação para o usuário repetir imitando ritmo e entonação.
- **Histórico de gravações por termo**, permitindo comparar tentativas antigas com recentes e perceber evolução.
- Política de retenção das gravações configurável (ex.: manter as últimas N por termo).

### F-11 — Áudio de referência (TTS)

- Geração de áudio para o termo e para cada frase de exemplo, via serviço de TTS.
- Áudios gerados são armazenados e reaproveitados (evitar regenerar a cada reprodução).
- Variante de sotaque padrão: americano (configurável no futuro).
- **Implementado na E4** ([FRD](term-audio/frd-term-audio.md)): áudio do termo, das frases da IA, das frases de contexto e das frases próprias, gerado no worker depois do enriquecimento, inclusive para os termos antigos; botões no detalhe e no cartão (frente e verso), frases também a 0,75×, pré-carregamento do próximo cartão e reprodução automática opcional. Voz única `en-US-Chirp3-HD-Achird` (Google Cloud TTS), sotaque americano sem opção de troca (q7). Custo real (zero dentro da franquia mensal) no limite diário da E2, com trava mensal da franquia.

### F-12 — Painel e estatísticas

- Quantidade de termos por estado (new, learning, review, mastered, leech).
- Revisões realizadas por dia, sequência de dias (streak).
- Taxa de acerto por tipo de exercício.
- Evolução da nota média de pronúncia.
- Previsão de carga de revisões dos próximos dias.
- Evolução das métricas do diário (F-18) e do nível estimado (F-19).
- Progresso nos vídeos praticados (F-17).
- **Parte inicial, na repaginação** ([FRD](redesign/frd-redesign.md)): ofensiva da conta com recorde e calendário, meta do dia, % de acertos do dia e contagem de termos por estado, estes três por idioma. Em produção desde 2026-12-22. O restante da lista continua na Fase 3.

### F-13 — Organização e navegação

- Lista de termos com busca, filtros (estado, tipo de termo, nível CEFR, fonte) e ordenação.
- Agrupamento por fonte (ex.: "palavras do vídeo X").
- Tags livres criadas pelo usuário.
- Página de detalhe do termo exibindo todo o enriquecimento, ocorrências, imagem, frases, áudios, gravações e histórico de revisões.

### F-14 — Exportação e backup (removida)

Removida do escopo em 2026-12-23, com a exportação para o Anki: com o uso, não se mostrou necessária. O backup do banco é da operação ([ADR 0002](adr/0002-postgres-on-vps-with-offsite-backup.md)) e não muda.

### F-15 — Conteúdo gerado de prática extra (futuro)

- Geração de um texto curto ou mini-história usando vários termos em aprendizado.
- Possível leitura em voz alta desse texto com avaliação de pronúncia.

### F-16 — Gerador de palavras frequentes (fora do escopo)

Saiu do escopo em 2026-12-23 e virou a ideia [I-14](ideas.md#i-14--descoberta-de-palavras-frequentes), com a especificação original. Motivo: palavras que o usuário encontrou num contexto, ou que quis dizer, valem mais do que uma lista de palavras que ele nunca viu.

### F-17 — Estúdio de vídeo

Transforma um vídeo em material de prática de escuta, pronúncia e vocabulário. Dividido em três partes.

#### F-17.1 — Ingestão e transcrição

- **Upload (caminho preferencial):** arquivo de vídeo ou áudio → object storage → extração do áudio com ffmpeg → transcrição com **timestamps por palavra** → segmentação em frases.
- **YouTube:**
  - Reprodução e controle via **YouTube IFrame Player API oficial** (pausar, pular para um tempo, velocidade, loop). Isso não apresenta problema.
  - **Obtenção da transcrição é o ponto delicado:** a API oficial só permite baixar legendas de vídeos do próprio dono; bibliotecas que extraem transcrições de vídeos de terceiros e ferramentas que baixam o áudio operam fora dos termos de uso do YouTube. **Decisão em aberto (seção 15, questão 13).**
  - Implementar a obtenção de transcrição atrás do port `VideoTranscriptSource`, isolado e desativável.
  - Alternativa sempre disponível: o usuário colar a transcrição manualmente.
- **Segmentação:** legendas automáticas costumam ser quebradas por tempo, não por frase. Ressegmentar em frases usando timestamps por palavra e pontuação, com apoio de LLM quando necessário. O usuário pode corrigir o texto e os limites de cada segmento.
- Processamento **assíncrono** (job), com status visível ao usuário.
- Duração máxima de vídeo configurável (controle de custo de transcrição).

#### F-17.2 — Modos de assistir

| Modo | Descrição |
|---|---|
| **Legenda interativa** | Reprodução normal com legenda sincronizada; clicar numa palavra abre a captura (F-01) já preenchida com frase, link e timestamp. |
| **Shadowing guiado** | O vídeo pausa ao fim de cada segmento; o usuário pode ouvir o trecho quantas vezes quiser, grava a repetição e recebe avaliação de pronúncia (F-09) usando o texto do segmento como referência. |
| **Ditado** | O vídeo pausa ao fim de cada segmento; o usuário digita o que ouviu e o sistema compara com a transcrição, destacando diferenças. |
| **Loop de trecho** | Repete um segmento, opcionalmente em velocidade reduzida (ex.: 0,75x). |
| **Legenda progressiva** | Níveis de apoio: legenda completa → apenas palavras-chave → sem legenda. |

Regras e cuidados:
- O texto de referência do segmento é exibido antes da gravação e pode ser corrigido, pois erros de transcrição contaminariam a avaliação de pronúncia.
- Tentativas de shadowing geram `PronunciationAttempt` vinculadas ao segmento.
- Limitação conhecida: as APIs de avaliação comparam a fala com um modelo de falante nativo, não com o áudio original do vídeo. Comparação de entonação com o áudio original é funcionalidade futura.
- Progresso por vídeo: segmentos praticados, nota média de pronúncia, acertos no ditado.

#### F-17.3 — Extração de termos para o nível do usuário

Pipeline:
1. Transcrição → tokenização e **lematização** (ex.: spaCy), para que "gave" e "giving" virem "give".
2. Remoção de stopwords, nomes próprios e números.
3. Remoção de lemas já existentes no banco ou conhecidos (F-19).
4. Filtro pela faixa de frequência adequada (ligeiramente acima da faixa atual do usuário).
5. LLM identifica **expressões de várias palavras** (phrasal verbs, idioms, colocações), que a análise palavra por palavra não captura, e ranqueia os candidatos por utilidade.
6. Resultado: lista de `TermCandidate` com frase do segmento e timestamp.

Regras:
- Limite de candidatos por vídeo (padrão sugerido: 10–20).
- O usuário revisa cada candidato: aceitar, rejeitar ou marcar como conhecido.
- Candidatos aceitos viram `Term` + `Occurrence` com `source_url` e `source_timestamp_seconds`, alimentando diretamente o vídeo de origem (F-05).

### F-18 — Diário

Espaço de **produção livre** em inglês, com avaliação, sugestões e acompanhamento da evolução.

> Ideia a considerar no FRD: escrever em português ou misturando os idiomas ([I-23](ideas.md#i-23--diário-com-apoio-do-português)).

**Entrada:**
- Por **texto** ou por **áudio**.
- Data, título opcional e tema opcional.
- Sugestões de tema geradas pela IA, preferencialmente incentivando o uso de termos que o usuário está aprendendo.
- O conteúdo original é **imutável**. Edições geram uma nova versão vinculada à original.

**Entrada por áudio:**
- Áudio armazenado → transcrição → a transcrição é avaliada como texto.
- Avaliação de pronúncia **sem roteiro** (unscripted), se o provedor suportar (confirmar; questão 15).
- Métricas próprias calculadas a partir dos timestamps: palavras por minuto e pausas longas.
- O usuário pode ouvir a própria gravação (mesma experiência de F-10).

**Avaliação (feedback sem sobrecarregar):**
- Versão reescrita de forma mais natural, exibida ao lado da original.
- **No máximo 3 pontos prioritários**, explicados em pt-BR.
- Demais correções categorizadas (gramática, vocabulário, naturalidade, pronúncia), disponíveis mas recolhidas por padrão.
- Sugestões de onde termos em aprendizado poderiam ter sido usados.
- Destaque de termos do banco usados corretamente (registrado como evidência no modelo do aprendiz; efeito no FSRS é questão em aberto, questão 16).

**Padrões de erro:**
- A IA classifica cada erro; erros recorrentes (padrão sugerido: mesmo padrão em 3 ou mais entradas) viram `ErrorPattern`.
- Com confirmação do usuário, um padrão de erro gera um cartão `error_correction` no FSRS (ex.: "I have 30 years" → "I am 30 years old").

**Métricas por entrada** (objetivas, **calculadas em código**, não pelo LLM):
- Contagem de palavras e comprimento médio de frase.
- Diversidade lexical com **MTLD** (não usar a razão simples palavras únicas/total, que depende do tamanho do texto).
- Proporção de palavras fora das 2.000 mais frequentes.
- Erros por 100 palavras, por categoria.
- No áudio: palavras por minuto, pausas longas, notas de fluência e prosódia (se disponíveis).
- Estimativa de nível CEFR feita pelo LLM, tratada como **indicador ruidoso** (observar tendências, não valores isolados).

**Relatório de evolução:**
- Gráficos mensais das métricas e do nível estimado.
- Para comparação justa, as entradas antigas são **reavaliadas com o avaliador atual** (mesmo modelo, prompt e versão de métricas). Executado como job em lote, exibindo o custo estimado antes da confirmação.

**Privacidade:** o diário contém os dados mais pessoais do app. Verificar a política de retenção de dados dos provedores de IA; permitir exclusão completa de entradas e áudios.

### F-19 — Modelo do aprendiz (LearnerProfile)

> **Ainda não implementado.** A versão inicial saiu do MVP com a F-16 (2026-12-23). O componente volta quando uma funcionalidade precisar dele (provavelmente o diário, F-18), só com o que ela usar.

Componente transversal do domínio que representa **o que o usuário sabe**. Contém:

- **Palavras conhecidas** (lemas), com a origem do conhecimento: marcada como "já sei", cartão dominado (F-07), uso correto no diário (F-18) ou importação. Palavras conhecidas não precisam ter cartões.
- **Faixa de frequência** e **tamanho de vocabulário** estimados.
- **Nível estimado** ao longo do tempo (série histórica).
- **Padrões de erro** recorrentes (F-18).
- Preferências de aprendizado (interesses, sotaque), que podem migrar de `User.settings`.

Consumidores:

| Funcionalidade | Uso do modelo do aprendiz |
|---|---|
| F-02 / F-03 | Ajustar explicações e frases ao nível e aos interesses. |
| F-17.3 | Filtrar e ranquear candidatos extraídos de vídeos. |
| F-18 | Sugerir uso de termos em aprendizado; registrar padrões de erro. |
| F-12 | Exibir evolução do vocabulário e do nível. |

Regra: toda alteração no modelo do aprendiz é registrada como `KnowledgeEvent` (log imutável), permitindo auditoria e recálculo.

### F-20 — Frases com termos sorteados

Prática de **produção**: saber o significado de um termo não garante saber usá-lo.

- O app sorteia **N termos** do usuário cujos cartões já começaram a ser revisados.
- O usuário escreve **uma frase** usando esses termos.
- A IA avalia a frase: gramática, uso de cada termo no sentido certo e naturalidade; sugere melhorias e uma versão reescrita, com feedback em pt-BR (mesma regra de não sobrecarregar do F-18).
- **Primeira etapa (E5):** além de escrever, o usuário pode gravar a frase e ouvir a própria voz para tentar melhorar a pronúncia, sem avaliação automática do áudio.
- **Segunda etapa (Fase 2, §14):** avaliação da gravação (transcrição e pronúncia) e frase só falada, sem escrita; reaproveita F-09/F-10 e depende de q15.
- Generaliza a produção escrita do F-08 (item 4) para vários termos, como prática separada da sessão de revisão.
- **Implementado na E5** ([FRD](sentence-production/frd-sentence-production.md)): tela "Praticar" que sorteia 2 a 4 termos (padrão 3, lembrado no aparelho) entre os cartões não suspensos já revisados, com peso 3 para `leech`, 2 para `learning`/`review` e 1 para `mastered`, deixando de fora os termos das 3 últimas rodadas enquanto houver alternativas; trocar um termo e sortear de novo antes do primeiro envio. A IA avalia na hora, com o usuário esperando: ✅/⚠️/❌ por termo, até 3 correções, versão sugerida (com áudio da voz da E4, também a 0,75×), naturalidade (natural, compreensível mas estranho, forçado) e comentário em pt-BR. Reenviar cria nova tentativa na mesma rodada; gravação da própria leitura (até 30 s, a última por tentativa); histórico das rodadas e seção "Frases que você escreveu" no detalhe do termo. Custo no limite diário da E2; nenhum efeito no FSRS.

### F-21 — Vários idiomas de estudo

O idioma estudado vira um **curso** ([FRD](multi-language/frd-multi-language.md), [ADR 0019](adr/0019-study-languages-as-courses.md)).

- O usuário adiciona idiomas ao perfil (não remove) e troca o **idioma ativo** por um seletor com bandeira (no topo do Início no celular, no menu lateral no desktop), com o número de cartões a revisar hoje em cada idioma. O idioma ativo fica no servidor: trocar no celular vale no desktop.
- Cada termo pertence a um idioma para sempre; o mesmo texto pode existir em dois idiomas. Lista, captura (individual e em lote), revisão, prática, histórico e contadores mostram só o idioma ativo.
- Nível CEFR, novos por dia e revisões por dia são **por idioma**; retenção desejada e limiares de domínio continuam globais.
- O enriquecimento tem uma base comum e campos específicos por idioma: inglês com IPA e flexões; coreano com romanização, formas por nível de fala (informal, polido e formal, no presente e no passado para verbos e adjetivos; equivalentes de cada nível para expressões que variam) e nível de fala. Cada sentido traz a definição no idioma estudado e em pt-BR; em A1/A2 a de pt-BR é a exibida.
- Áudio com uma voz por idioma (Chirp 3 HD, [ADR 0017](adr/0017-tts-google-cloud-chirp3.md)); prompts do enriquecimento e da avaliação por idioma ([ADR 0015](adr/0015-llm-provider-gemini.md)). Na prática do coreano, as frases são em Hangul.
- Formulários funcionam com o teclado coreano (o Enter da composição não envia), e os textos são normalizados em NFC.
- **Idioma novo** = registro no domínio, campos específicos, seções dos prompts, voz, bandeira e componente de campos; sem mudança em telas, rotas ou tabelas.
- **Funcionalidades futuras** (lacuna e múltipla escolha da F-08, pronúncia da F-09, diário da F-18) consideram o idioma do termo desde o FRD.
- **Implementado** em 2026-12-10 (inglês e coreano). Fora do escopo: remover idioma, idioma nativo configurável, detecção automática do idioma do termo (ideia I-07), Hanja, escala TOPIK e romanização como resposta.

### F-22 — Contas, convites e controle de acesso

Abre o app para o beta fechado. Promove a ideia [I-13](ideas.md#i-13--cadastro-com-o-google-e-recuperação-de-senha). Detalhes no [FRD](accounts/frd-accounts.md), em três entregas (convite, Google e limites; e-mail e exclusão; textos legais, adiada); exige um ADR novo, porque muda o [ADR 0003](adr/0003-auth-password-server-side-sessions.md).

- Cadastro **só por convite** (decidido em 2026-12-23), com senha ou com a conta do Google.
- "Esqueci minha senha" por e-mail, com link de uso único e validade curta.
- Limite de custo de IA por usuário e um limite global, definidos pelo operador.
- Exclusão da própria conta e dos dados; política de privacidade e termos de uso.
- Escolha guiada dos interesses, no cadastro e nas configurações, e ajuste da tela Ofensiva (alinhamento dos cartões e fuso no rodapé).
- **Implementado (PR 1 da entrega A):** limite diário por conta (padrão US$ 0,20) e limite global mensal (padrão US$ 20,00), alterados só pela CLI ([ADR 0024](adr/0024-ai-spending-limits.md)); as configurações mostram o uso do dia em porcentagem, sem valores; suspensão de conta; temas de interesse prontos além do texto livre; ajuste da Ofensiva. Convite e cadastro estão no item seguinte.
- **Implementado (PR 2 da entrega A):** convites pela CLI (link mostrado só na criação; 7 dias e 1 conta por padrão); cadastro em três passos (conta, idioma e nível, interesses); login e cadastro com o Google, com a senha pedida uma vez para ligar uma conta existente ([ADR 0023](adr/0023-invite-signup-google-identity.md)). Falta o deploy. E-mail e exclusão (entrega B) e textos legais (entrega C) não implementados.

### F-23 — Reportar problema no conteúdo

Permite avisar que uma frase, tradução ou opção não faz sentido.

- Um toque durante a revisão, com confirmação; motivo e comentário opcionais.
- Guarda uma **cópia do que estava na tela** (usuário, idioma, termo, sentido, frase, tipo de exercício, opções, versão do prompt), porque o conteúdo pode ser gerado de novo depois.
- Avaliação manual no início; automatizar só se o volume pedir.
- **Adiada em 2026-12-25** para depois da F-22, antes do primeiro convite. Decisões já tomadas com o usuário, a detalhar no FRD:
  - um aviso por cartão, só na revisão, pelo menu ⋯, antes e depois da resposta; motivos: frase, tradução, sentido que não combina com a frase, opções ou resposta, áudio, outro;
  - os motivos são os mesmos em qualquer cartão e a confirmação não mostra conteúdo, para não revelar a resposta ([ADR 0016](adr/0016-review-scheduling-and-session.md));
  - o cartão segue normal: nota, agendamento e meta não mudam;
  - só registra, sem refazer nem corrigir o conteúdo;
  - termo excluído mantém o aviso; conta excluída apaga os avisos;
  - a forma de consultar e encerrar os avisos (consulta pronta no runbook, CLI ou tela) fica para o FRD.
- Casos que motivaram: "skin" como verbo na frase, com o sentido do substantivo ("casca"); "you owe me" em frase incoerente; "(a)" só na opção certa.

### F-24 — Captura escrevendo em português

O usuário escreve em português o que quer dizer, e o app sugere expressões no idioma ativo para ele escolher. Promove a ideia [I-11](ideas.md#i-11--captura-escrevendo-em-português), de 2026-12-22. [FRD](portuguese-capture/frd-portuguese-capture.md), [blueprint](portuguese-capture/blueprint-portuguese-capture.md).

- Uma sugestão no caso comum; até 3 só quando o português é ambíguo ou o idioma faz uma distinção que muda o uso, cada uma dizendo quando usar.
- A sugestão é salva com um toque, sem passar pelo formulário da captura.
- O texto em português fica guardado na ocorrência e orienta o enriquecimento, que destaca o sentido pretendido.
- **Implementado:** tela própria, aberta pela captura de um termo; busca síncrona na `api` e salvamento pela fila de sempre ([diagrama](how-it-works.md#escrever-em-português)). Faltam o deploy e a validação em produção.

### F-25 — Lembretes por notificação

Notificações no celular para o usuário voltar a estudar. Promove a ideia [I-17](ideas.md#i-17--lembretes-por-notificação-no-celular). [FRD](reminders/frd-reminders.md), [blueprint](reminders/blueprint-reminders.md), [ADR 0021](adr/0021-scheduled-reminders-web-push.md).

- Quatro avisos: primeira palavra (conta sem termos), lembrete diário, ofensiva em perigo e volta após ausência.
- O app oferece os lembretes no início sem termos e no fim da primeira sessão; as configurações só ajustam o horário ou desligam.
- No máximo dois avisos por dia, nenhum para quem já estudou e silêncio depois do 7º dia sem estudo.
- **Implementado:** Web Push enviado pelo `worker` numa tarefa própria, service worker próprio e registro por aparelho (tabelas `reminder_preferences`, `push_devices` e `reminder_slots`); operação no [runbook](../deploy/README.md#11-lembretes-f-25). Falta a validação em produção.

### F-26 — Horário local

Cada conta tem o seu fuso, detectado pelo celular, e tudo o que depende de "hoje" passa a segui-lo, no lugar do horário de Brasília. [FRD](local-time/frd-local-time.md).

- Vale para dias estudados, ofensiva, limites diários, vencimentos e lembretes.
- Limites de gasto com IA e a franquia de áudio continuam em Brasília.
- **Implementado:** `users.time_zone`, informado pelo app (`PUT /time-zone`), e a linha do fuso na seção Lembretes ([ADR 0022](adr/0022-account-time-zone.md)). Falta a validação em produção.

### F-27 — Estabilidade e monitoramento

Nenhuma ação deixa a tela presa, e falhas passam a ser vistas sem depender de relatos. [Blueprint](reliability/blueprint-reliability.md), [ADR 0025](adr/0025-monitoring-sentry.md).

- Toda requisição termina em resposta ou erro dentro de um limite de tempo, no app e no banco.
- Erros, tempos de resposta e logs do app, da API e do worker vão ao Sentry, sem o que a pessoa estuda nem dados que a identifiquem além do id interno.
- **Implementado:** limites de tempo e monitoramento; operação no [runbook](../deploy/README.md#12-monitoramento-f-27). Faltam a configuração do Sentry, a validação em produção e as telas de conexão (PR 2).

---

## 6. Requisitos não funcionais

| Tema | Requisito |
|---|---|
| Plataforma | Web responsiva + PWA instalável (desktop e mobile). Prioridade de UX: celular. |
| Desempenho | Captura de termo responde em < 300 ms (enriquecimento é assíncrono). Sessão de revisão sem esperas perceptíveis entre cartões (pré-carregar o próximo cartão e seus áudios). |
| Disponibilidade | Uso pessoal; sem SLA formal. Falhas de APIs externas não podem bloquear a revisão de cartões já enriquecidos. |
| Resiliência | Jobs de IA com retries e backoff; termos com falha de enriquecimento ficam marcados como `failed` e podem ser reprocessados manualmente. |
| Segurança | Chaves de API **somente no backend**, nunca expostas ao frontend. HTTPS obrigatório em produção (também exigido pelo navegador para acesso ao microfone). Autenticação simples: e-mail + senha com sessão server-side em cookie `HttpOnly` ([ADR 0003](adr/0003-auth-password-server-side-sessions.md)). |
| Privacidade | Gravações de voz são dados pessoais. Armazenar com acesso privado (URLs assinadas), política de retenção configurável, opção de apagar. |
| Custos | Meta: dentro de camadas gratuitas ou poucos dólares/mês. Cachear tudo que for gerado (enriquecimento, imagens, TTS). Registrar uso/custo estimado por chamada de API. |
| Observabilidade | Logs estruturados, registro de chamadas a provedores de IA (provedor, modelo, tokens, latência, custo estimado, sucesso/erro). Erros, tempos e logs no Sentry, só com os dados permitidos (F-27, [ADR 0025](adr/0025-monitoring-sentry.md)). |
| Manutenibilidade | Provedores externos atrás de interfaces (ports/adapters) para permitir troca de LLM, TTS, imagem e pronúncia sem impacto no domínio. |
| Testabilidade | Testes unitários do domínio (incluindo integração com FSRS), testes de API, e fakes/mocks para todos os provedores externos. Nenhum teste automatizado deve chamar APIs pagas reais. |
| Portabilidade | Código em containers (Docker) para facilitar deploy em qualquer provedor. |

## 7. Stack tecnológica

### 7.1 Decisões tomadas

| Camada | Tecnologia | Justificativa |
|---|---|---|
| Backend | **Python + FastAPI** | Ecossistema Python é o mais forte para IA e áudio; async nativo é ideal para chamadas I/O-bound a APIs externas; Pydantic integra com saídas estruturadas de LLM; OpenAPI gerado automaticamente. |
| Frontend | **React + TypeScript + Vite (SPA)** | Simples, maduro, ótimo suporte a APIs do navegador (MediaRecorder). SSR/Next.js descartado: não há necessidade de SEO e adicionaria um segundo servidor sem benefício. |
| Ferramentas Python | **uv + Python 3.14** | Velocidade e reprodutibilidade ([ADR 0004](adr/0004-python-tooling-uv-python-314.md)). |
| Ferramentas Node | **pnpm + Node 26 LTS** | [ADR 0005](adr/0005-frontend-tooling-pnpm-node-26.md). |
| Persistência | **PostgreSQL 18 + SQLAlchemy 2.0 async + psycopg 3 + Alembic** | Domínio separado do ORM onde há regra ([ADR 0006](adr/0006-persistence-sqlalchemy-psycopg-domain-separation.md)). |
| Testes backend | **pytest + pytest-asyncio + testcontainers** | [ADR 0007](adr/0007-backend-testing-testcontainers.md). |
| Roteamento / estado de servidor | **TanStack Router + TanStack Query** | [ADR 0008](adr/0008-frontend-routing-tanstack-router.md). |
| Client da API | **openapi-typescript + openapi-fetch + openapi-react-query** | [ADR 0009](adr/0009-api-client-openapi-fetch-versioned.md). |
| Hospedagem | **VPS + Docker Compose + Caddy** | [ADR 0001](adr/0001-hosting-vps-compose-caddy.md), [ADR 0002](adr/0002-postgres-on-vps-with-offsite-backup.md), [ADR 0010](adr/0010-docker-images-and-compose-layout.md), [ADR 0013](adr/0013-shared-edge-caddy-on-host.md) (TLS no Caddy de borda do host, compartilhado com outras aplicações da VPS). |
| Autenticação | **E-mail + senha (Argon2) + sessão server-side** | [ADR 0003](adr/0003-auth-password-server-side-sessions.md). |
| Jobs assíncronos | **Fila no Postgres + serviço `worker`** | O próprio termo é o item da fila (`SKIP LOCKED`); sem Redis ([ADR 0014](adr/0014-postgres-queue-and-worker-service.md)). |
| LLM | **Gemini (`google-genai`), pago por uso** | Modelo `gemini-3.5-flash-lite`, atrás do port `LLMProvider` ([ADR 0015](adr/0015-llm-provider-gemini.md)). |
| Qualidade | **Ruff, mypy strict, ESLint + Prettier, Vitest + Testing Library + MSW, pre-commit** | Detalhes na [especificação do scaffolding](scaffolding-specification.md#9-ferramentas-de-qualidade). |
| UI / PWA | **Tailwind CSS v4 + shadcn/ui, vite-plugin-pwa** | Especificação do scaffolding, seção 8. |

### 7.2 Recomendações (a confirmar na implementação)

> Os itens já decididos no scaffolding estão na tabela 7.1 e na [especificação do scaffolding](scaffolding-specification.md). Os demais itens desta seção continuam como recomendações para as entregas que os usarem.

**Backend**

- ORM: SQLAlchemy 2.0 (async) ou SQLModel; migrações com Alembic.
- Banco: PostgreSQL (permite JSONB para o payload de enriquecimento). Opções gerenciadas com camada gratuita podem ser usadas.
- Validação/schemas: Pydantic v2.
- Repetição espaçada: biblioteca oficial `fsrs` (Python) mantida pela organização open-spaced-repetition. **Verificar a versão atual e a API da biblioteca antes de implementar**, pois ela evoluiu entre versões.
- Jobs assíncronos: decidido na E2 (fila no Postgres, [ADR 0014](adr/0014-postgres-queue-and-worker-service.md)).
- Áudio: `ffmpeg` (via subprocess ou `pydub`) para conversão de formatos.
- NLP: spaCy (tokenização, lematização, entidades nomeadas) e `wordfreq` ou listas de frequência importadas.
- Transcrição com timestamps por palavra: Whisper (API ou execução local, ex.: faster-whisper) ou provedor equivalente.
- Gerenciamento de dependências: `uv` ou Poetry.
- Qualidade: Ruff (lint + format), mypy ou pyright, pytest.

**Frontend**

- Estado de servidor: TanStack Query.
- Roteamento: React Router ou TanStack Router.
- Client da API gerado a partir do OpenAPI do FastAPI (ex.: `openapi-typescript` + `openapi-fetch`, ou Orval).
- PWA: `vite-plugin-pwa`.
- UI: biblioteca de componentes leve à escolha (ex.: Tailwind + shadcn/ui).
- Áudio: `MediaRecorder` API; visualização de forma de onda opcional (ex.: wavesurfer.js).
- Vídeo: YouTube IFrame Player API para vídeos do YouTube; elemento `<video>` nativo para uploads.
- Gráficos de evolução: biblioteca leve à escolha (ex.: Recharts).
- Qualidade: ESLint, Prettier, Vitest, Testing Library.

**Armazenamento de arquivos**

- Object storage compatível com S3 para imagens, áudios TTS e gravações do usuário.
- Em desenvolvimento local: MinIO via Docker, ou sistema de arquivos local atrás da mesma interface.
- **Decidido na E4** ([ADR 0018](adr/0018-audio-storage-vps-volume.md)): os áudios do TTS ficam no disco da VPS (volume Docker), atrás do port `AudioStorage`, servidos pela API com a sessão do dono. O MinIO foi descartado (repositório arquivado em 2026-04). Object storage (Cloudflare R2, com URLs assinadas) volta a ser avaliado quando houver arquivos grandes (vídeos e áudios longos, F-17) ou API e worker em máquinas diferentes.
- **E5:** as gravações da prática (F-20) ficam no mesmo volume, em `recordings/`, gravadas pela API; não são regeráveis e ficam fora do backup por decisão ([ADR 0018](adr/0018-audio-storage-vps-volume.md)).

**Provedores externos (candidatos, intercambiáveis)**

| Função | Candidatos |
|---|---|
| LLM (enriquecimento, frases, feedback) | Anthropic Claude, OpenAI |
| Geração de imagem | OpenAI Images, Stability, outros |
| Text-to-speech | **Escolhido na E4:** Google Cloud TTS, voz Chirp 3 HD Achird ([ADR 0017](adr/0017-tts-google-cloud-chirp3.md)); alternativa registrada: Gemini TTS |
| Speech-to-text | OpenAI Whisper (API ou local), Azure Speech |
| Avaliação de pronúncia | Azure Speech Pronunciation Assessment (candidato principal), Speechace, SpeechSuper |
| Transcrição com timestamps (vídeos, diário em áudio) | Whisper (API OpenAI ou local), Azure Speech, outros |
| Listas de frequência | NGSL, `wordfreq`, listas baseadas em legendas, PHaVE List (verificar licenças) |

### 7.3 Ambiente de desenvolvimento

- Monorepo com `backend/` e `frontend/`; comandos centralizados no `justfile`.
- `compose.yaml` de desenvolvimento com Postgres (Redis e MinIO entram quando necessários); backend e frontend rodam nativos com hot reload.
- Produção descrita em `deploy/compose.prod.yaml` (ver [especificação do scaffolding](scaffolding-specification.md#11-docker-e-deploy)).
- Variáveis de ambiente via `.env` (com `.env.example` versionado, sem segredos); segredos de produção em `/run/secrets`.

## 8. Arquitetura

### 8.1 Visão geral

Diagrama do que está construído: [Como funciona por dentro](how-it-works.md#visão-geral). Os itens abaixo descrevem o plano completo, inclusive o que ainda não existe (imagens, vídeos, pronúncia e diário).

- A **API** atende o frontend: CRUD de termos, sessões de revisão, envio de respostas, upload de gravações.
- O **worker** processa tarefas lentas: enriquecimento, geração de frases, imagens, TTS, ingestão e transcrição de vídeos, extração de termos, avaliação de diário e reavaliações em lote.
- **Na E5**, a avaliação de frases da prática (F-20) e o áudio da versão sugerida rodam **na API, na própria requisição**, porque o usuário espera a resposta na tela; o worker fica como reserva do áudio ([ADR 0014](adr/0014-postgres-queue-and-worker-service.md)).
- **Avaliação de pronúncia** pode ser síncrona (o usuário espera o feedback logo após gravar, tipicamente alguns segundos) ou assíncrona com polling. Começar síncrona e medir.

### 8.2 Organização do backend

Arquitetura em camadas inspirada em hexagonal / ports and adapters, sem exagero de cerimônia:

```
backend/
  app/
    api/            # routers FastAPI, schemas de request/response
    domain/         # entidades, regras de negócio, serviços de domínio
    application/    # casos de uso (orquestram domínio + ports)
    ports/          # interfaces (Protocol) para provedores externos e repositórios
    adapters/       # implementações: llm/, tts/, image/, stt/, pronunciation/, storage/, db/
    workers/        # definição dos jobs assíncronos
    core/           # config, logging, segurança, DI
    cli/            # comandos administrativos (ex.: create-user)
  migrations/
  tests/
    unit/
    integration/
    api/            # testes de endpoint (app completo, provedores fake)
    fakes/          # implementações fake dos ports para testes
```

Estrutura completa (incluindo `deploy/` e arquivos de configuração): [especificação do scaffolding](scaffolding-specification.md#2-estrutura-de-diretórios).

Interfaces (ports) previstas:

- `LLMProvider` — enriquecimento estruturado, geração de frases, avaliação de frase escrita, feedback de pronúncia.
- `ImageProvider` — gerar imagem a partir de prompt.
- `TTSProvider` — sintetizar áudio a partir de texto.
- `SpeechToTextProvider` — transcrever áudio, com timestamps por palavra quando solicitado (vídeos e diário).
- `PronunciationAssessor` — avaliar áudio contra texto de referência.
- `ObjectStorage` — salvar, ler, gerar URL assinada, apagar. Na E4, os áudios usam o port mais simples `AudioStorage` (salvar, apagar, caminho do arquivo) sobre o disco da VPS ([ADR 0018](adr/0018-audio-storage-vps-volume.md)).
- `Scheduler` (SRS) — encapsula a biblioteca FSRS.
- `VideoTranscriptSource` — obter transcrição de vídeos externos (ex.: YouTube); isolado e desativável (ver F-17.1).
- `WordFrequencyProvider` — consultar frequência e faixa de lemas; fornecer listas de frequência.
- `TextAnalyzer` — tokenização, lematização e métricas textuais (ex.: MTLD), implementado com spaCy.

### 8.3 Organização do frontend

```
frontend/
  src/
    api/            # client gerado + hooks TanStack Query
    routes/         # rotas por arquivo (TanStack Router); finas, montam componentes de features/
    features/
      capture/      # adicionar termo, importação em lote
      terms/        # lista, detalhe, edição
      review/       # sessão de revisão, tipos de exercício
      pronunciation/# gravação, playback, feedback, shadowing
      stats/        # painel
      discover/     # gerador de palavras frequentes, teste de nivelamento
      video/        # estúdio de vídeo: player, modos de prática, extração de termos
      journal/      # diário: escrita, gravação, avaliação, evolução
      settings/
    components/     # componentes compartilhados
    lib/            # utilitários (áudio, formatação)
```

### 8.4 Fluxo: captura e enriquecimento

Construído. Diagrama e explicação: [Captura e enriquecimento de um termo](how-it-works.md#captura-e-enriquecimento-de-um-termo).

### 8.5 Fluxo: revisão de pronúncia

> **Plano inicial, ainda não construído (F-09).** O armazenamento desenhado aqui é anterior ao ADR [0018](adr/0018-audio-storage-vps-volume.md): rever ao especificar a funcionalidade.

```mermaid
sequenceDiagram
    participant U as Usuário
    participant API
    participant OS as Storage
    participant PA as Avaliação de pronúncia
    participant LLM
    U->>API: POST /cards/{id}/pronunciation-attempts (áudio)
    API->>OS: salva gravação original
    API->>API: converte para WAV/PCM (ffmpeg)
    API->>PA: avalia (áudio + texto de referência)
    PA-->>API: notas por palavra/fonema
    API->>LLM: gera feedback didático pt-BR
    API->>API: mapeia nota -> rating FSRS e atualiza Card
    API-->>U: notas + feedback + URL da gravação
```

### 8.6 Fluxo: ingestão de vídeo e extração de termos

> **Plano inicial, ainda não construído (F-17).** A fila e o armazenamento desenhados aqui são anteriores aos ADRs [0014](adr/0014-postgres-queue-and-worker-service.md) e [0018](adr/0018-audio-storage-vps-volume.md): rever ao especificar a funcionalidade.

```mermaid
sequenceDiagram
    participant U as Usuário
    participant API
    participant W as Worker
    participant TR as Transcrição
    participant LLM
    U->>API: POST /videos (upload ou URL)
    API->>API: cria Video (status=pending) e enfileira job
    API-->>U: 202 (processando)
    W->>W: extrai áudio (ffmpeg)
    W->>TR: transcreve com timestamps por palavra
    TR-->>W: palavras + tempos
    W->>W: segmenta em frases (pontuação + LLM)
    W->>W: lematiza e filtra por frequência e LearnerProfile
    W->>LLM: identifica expressões e ranqueia candidatos
    W->>W: salva VideoSegments e TermCandidates (status=ready)
    U->>API: aceita candidatos
    API->>API: cria Terms + Occurrences com timestamp e enfileira enriquecimento
```

### 8.7 Fluxo: avaliação de entrada do diário

> **Plano inicial, ainda não construído (F-18).** A fila e o armazenamento desenhados aqui são anteriores aos ADRs [0014](adr/0014-postgres-queue-and-worker-service.md) e [0018](adr/0018-audio-storage-vps-volume.md): rever ao especificar a funcionalidade.

```mermaid
sequenceDiagram
    participant U as Usuário
    participant API
    participant W as Worker
    participant TR as Transcrição
    participant LLM
    U->>API: POST /journal (texto ou áudio)
    API->>API: salva JournalEntry original (imutável) e enfileira avaliação
    API-->>U: 202
    W->>TR: transcreve (se áudio)
    W->>W: calcula métricas objetivas (TextAnalyzer)
    W->>LLM: avaliação estruturada (correções, reescrita, sugestões)
    W->>W: salva JournalEvaluation, atualiza ErrorPatterns e LearnerProfile
    U->>API: GET /journal/{id}
    API-->>U: original + reescrita + 3 pontos prioritários + métricas
```

## 9. Modelo de domínio

> Proposta inicial. Nomes em inglês. Tipos indicativos. Todas as entidades têm `id` (UUID), `created_at` e `updated_at`, omitidos abaixo por brevidade.

### 9.1 Diagrama

> **Mistura o que existe e o que é plano.** Ainda não têm tabela: `MEDIA_ASSET`, `TAG`, `PRONUNCIATION_ATTEMPT`, `JOB`, `LEARNER_PROFILE`, `KNOWN_WORD`, `KNOWLEDGE_EVENT`, `WORD_LIST`, `WORD_LIST_ENTRY`, `VIDEO`, `VIDEO_SEGMENT`, `TERM_CANDIDATE`, `JOURNAL_ENTRY`, `JOURNAL_EVALUATION` e `ERROR_PATTERN`. Os áudios ficam em `audio_clips`, e as filas, nas próprias tabelas dos itens.

```mermaid
erDiagram
    USER ||--o{ TERM : owns
    TERM ||--o{ OCCURRENCE : "found in"
    OCCURRENCE ||--o| OCCURRENCE_TRANSLATION : "translated as"
    TERM ||--o| TERM_ENRICHMENT : has
    TERM ||--o{ EXAMPLE_SENTENCE : has
    TERM ||--o{ MEDIA_ASSET : has
    TERM ||--o{ CARD : generates
    TERM }o--o{ TAG : tagged
    CARD ||--o{ REVIEW_LOG : "reviewed in"
    CARD ||--o{ PRONUNCIATION_ATTEMPT : "practiced in"
    PRONUNCIATION_ATTEMPT ||--|| MEDIA_ASSET : recording
    USER ||--o{ JOB : triggers
    USER ||--|| LEARNER_PROFILE : has
    LEARNER_PROFILE ||--o{ KNOWN_WORD : contains
    LEARNER_PROFILE ||--o{ KNOWLEDGE_EVENT : records
    WORD_LIST ||--o{ WORD_LIST_ENTRY : contains
    USER ||--o{ VIDEO : owns
    VIDEO ||--o{ VIDEO_SEGMENT : has
    VIDEO ||--o{ TERM_CANDIDATE : suggests
    VIDEO_SEGMENT ||--o{ PRONUNCIATION_ATTEMPT : "practiced in"
    USER ||--o{ JOURNAL_ENTRY : writes
    JOURNAL_ENTRY ||--o{ JOURNAL_EVALUATION : "evaluated by"
    USER ||--o{ ERROR_PATTERN : has
    ERROR_PATTERN ||--o{ CARD : generates
    USER ||--o{ PRACTICE_ROUND : practices
    USER ||--o{ STUDY_DAY : studied
    PRACTICE_ROUND ||--o{ PRACTICE_ROUND_TERM : draws
    TERM |o--o{ PRACTICE_ROUND_TERM : "drawn as"
    PRACTICE_ROUND ||--o{ PRACTICE_ATTEMPT : has
```

### 9.2 Entidades

**User**
- `email`, `display_name`
- `time_zone` (F-26): região IANA da conta, nula enquanto nenhum aparelho a informar (vale Brasília); `time_zone_changed_at` guarda a última troca.
- `settings` (JSON): nível estimado, interesses, sotaque preferido, limites diários, metas, limiares de `mastered`/`leech`, retenção de gravações, parâmetros FSRS (retenção desejada).
  - **Implementado na E2** como tabela `user_settings` (1:1, colunas): `cefr_level` (padrão B1), `interests` (texto livre), `daily_cost_limit_usd` (padrão 0,50). Os demais itens entram como colunas nas entregas que os usarem.
  - **F-22** acrescentou `interest_topics` (temas prontos, além do texto livre) e baixou o padrão de `daily_cost_limit_usd` para 0,20, que só a CLI altera; o limite global fica em `service_limits` e a suspensão em `users.suspended_at`.
  - **E3** acrescentou `desired_retention` (padrão 0,90; 0,80 a 0,97), `new_cards_per_day` (10; 0 a 50), `reviews_per_day` (100; 10 a 500), `mastered_stability_days` (60; 14 a 365) e `leech_lapses` (5; 2 a 20). Retenção vale para agendamentos futuros, limites na próxima montagem da sessão e limiares reclassificam na hora.
  - **E4** acrescentou `autoplay_term` e `autoplay_sentence` (reprodução automática na revisão, desligadas por padrão). As chamadas ao TTS entram em `provider_call_logs` com `operation = synthesize_speech` e `input_characters`.
  - **Efeitos sonoros** (F-08) acrescentaram `sound_effects`, ligada por padrão.

**UserLanguage** (F-21) — idioma em estudo, uma linha por idioma do usuário (tabela `user_languages`, PK `user_id, language`).
- `language` (`en`, `ko`), `cefr_level` (padrão A1 ao adicionar), `new_cards_per_day` (10), `reviews_per_day` (100), `active` (no máximo um por usuário, por índice único parcial; pelo menos um, garantido pela migração e pela CLI), `created_at`, `updated_at`.
- A F-21 moveu `cefr_level`, `new_cards_per_day` e `reviews_per_day` de `user_settings` para esta tabela; os valores do usuário existente viraram a linha do inglês.

**Term** — o termo canônico.
- `user_id`
- `language` (F-21; `en`, `ko`): definido na captura pelo idioma ativo e nunca muda. Cartões, revisões, ocorrências e áudios herdam o idioma do termo.
- `text` (forma canônica, ex.: "give up")
- `normalized_text` (único por usuário e idioma desde a F-21, usado na deduplicação; regra de normalização na RN-001 do [FRD da captura](term-capture/frd-term-capture.md#4-regras-de-negócio))
- `term_type` (enum: word, phrasal_verb, idiom, collocation, slang, acronym, other)
- `status` (enum: pending, enriching, ready, failed, unrecognized)
- Fila e reprocessamento (E2, [ADR 0014](adr/0014-postgres-queue-and-worker-service.md)): `queued_at`, `processing_id`, `reprocess_requested`, `new_context_pending`, `text_confirmed`, `merge_target_id` (fusão proposta com outro termo), `spelling_corrected_from`
- `notes`
- `cefr_level` (opcional)
- `origin` (enum: manual, bulk_import, frequency_list, video_extraction, journal)
- `frequency_rank` (opcional)

**Occurrence** — cada vez que o usuário encontrou o termo.
- `term_id`
- `original_text` (forma como apareceu, ex.: "gave up")
- `context_sentence`
- `source_url`, `source_timestamp_seconds`, `source_title`
- `captured_at`
- `sense_index` (sentido do termo usado nesta ocorrência, índice em `payload.senses`; definido pela IA)
- `source_text_pt`, `source_distinction_pt` (F-24, opcionais): o que a pessoa escreveu em português e a distinção da sugestão escolhida; a aba Origem mostra os dois, e eles não são editáveis

**OccurrenceTranslation** — tradução para pt-BR da frase de contexto (0 ou 1 por Occurrence); a linha é o item da fila do worker ([ADR 0014](adr/0014-postgres-queue-and-worker-service.md)). Editar a frase apaga a linha.
- `occurrence_id`
- `status` (enum: pending, generating, ready, failed), `processing_id`, `failed_days`, `last_error_code`
- `translation_pt`, `model`, `prompt_version`, `ready_at`

**TermEnrichment** — resultado da IA (1:1 com Term; reprocessar sobrescreve).
- `term_id`
- `payload` (JSONB, validado pelo schema da seção 11.2)
- `provider`, `model`, `prompt_version`
- `edited_by_user` (bool)

**ExampleSentence**
- `term_id`
- `text`, `translation_pt`
- `used_form` (F-21): trecho exato da frase em que o termo aparece, flexionado ou conjugado (ex.: `먹었어요` para `먹다`); marca a frente do cartão. Nulo nas frases antigas e nas próprias.
- `origin` (enum: ai_generated, user_written; a frase de contexto fica na Occurrence)
- `position` (ordem das frases da IA)
- `sense_index` (E3: sentido usado pela frase da IA, índice em `payload.senses`; nulo nas frases próprias e nas geradas antes do prompt v2)
- `audio_asset_id` (opcional, futuro). Na E4, o áudio de uma frase é achado pelo texto (`AudioClip`), sem coluna na frase.

**MediaAsset** — qualquer arquivo armazenado.
- `user_id`, `term_id` (opcional)
- `kind` (enum: image, tts_audio, user_recording)
- `storage_key`, `mime_type`, `size_bytes`, `duration_ms` (áudio)
- `metadata` (JSON: prompt da imagem, voz do TTS etc.)
- **E4:** o áudio do TTS virou a entidade própria **AudioClip** (tabela `audio_clips`), que é também o item da fila de áudio ([ADR 0014](adr/0014-postgres-queue-and-worker-service.md)): `user_id`, `voice`, `text` (exato, sem espaço nas pontas) e `text_hash` (sha256), únicos por (`user_id`, `voice`, `text_hash`): textos iguais compartilham o áudio, e mudar o texto pede outro; `status` (`pending`, `generating`, `ready`, `failed`), `attempts` (até 3), `processing_id`, `queued_at`, `ready_at`, `size_bytes`, `mime_type`, `last_error_code`. Sem `term_id`: um áudio pode servir a vários termos. O arquivo fica em `{user_id}/{id}.mp3` (chave derivada, não gravada). `MediaAsset` fica para imagens e gravações.
- **E5:** as gravações da prática também não usam `MediaAsset`: ficam em colunas de `PracticeAttempt` (uma por tentativa).

**Card** — unidade de revisão (uma por habilidade por termo, ou uma por padrão de erro).
- `term_id` (opcional) **ou** `error_pattern_id` (opcional); exatamente um dos dois deve estar preenchido
- `skill` (enum: meaning, pronunciation, error_correction)
- `fsrs_state` (JSON ou colunas: estado, estabilidade, dificuldade, due, última revisão, contagem de lapsos etc., espelhando a estrutura da lib FSRS)
- `due_at` (coluna indexada para consultas de "cartões vencidos")
- `mastery` (enum derivado: new, learning, review, mastered, leech)
- `lapses`, `reps`
- `suspended` (bool)
- **Implementado na E3** (só `skill = meaning`, um cartão por termo, `UNIQUE(term_id, skill)`; `error_pattern_id` fica para a F-18): `user_id`, `term_id`, `skill`, `phase` (`learning`, `review`, `relearning`), `step`, `stability` e `difficulty` (nulos enquanto novo), `due_at`, `last_review_at`, `reps` (**`reps = 0` ⇔ novo**; a lib não tem estado novo), `lapses` (contados pelo app: Again em fase de revisão), `front_cursor` (rodízio da frase da frente), `suspended`, `term_ready_at` (primeiro `ready` do termo, usado na ordem dos novos) e `version` (concorrência otimista). `mastery` **não é gravado**: é derivado na leitura (§10.3). Criado quando o termo fica `ready` pela primeira vez; fusão e exclusão do termo apagam o cartão e o histórico por cascata.

**ReviewLog** — histórico imutável de cada revisão.
- `card_id`
- `exercise_type` (enum: recognition, listening, cloze, writing, pronunciation_word, pronunciation_sentence, shadowing, error_correction)
- `rating` (Again/Hard/Good/Easy)
- `rating_source` (enum: user, auto)
- `response_payload` (JSON: resposta digitada, frase escrita, feedback da IA etc.)
- `duration_ms`
- `reviewed_at`
- `fsrs_snapshot_before`, `fsrs_snapshot_after` (JSON, útil para auditoria e reotimização)
- **Implementado na E3**: `user_id`, `card_id`, `rating`, `rating_source` (sempre `user`), `exercise_type` (sempre `recognition`), `front_kind` (`occurrence`, `ai_sentence` ou nulo = só o termo) e `front_ref_id` (sem FK: as frases da IA são trocadas a cada reprocessamento), `duration_ms`, `was_new` (primeira nota do cartão), `reviewed_at`, `state_before`/`state_after` (snapshot do agendamento, `reps`, `lapses` e `front_cursor`) e `card_version_after`. O desfazer da última nota restaura `state_before` e apaga o registro (única exceção à imutabilidade). `response_payload` fica para os exercícios com resposta (E4+).
- **Repaginação** acrescentou `beyond_goal`: a nota foi dada num cartão que só apareceu por causa de "Continuar revisando" e fica fora da meta do dia.
- **F-26** acrescentou `study_day`: o dia em que a nota contou, no fuso da conta; usado nos contadores do dia e no desfazer.

**StudyDay** (F-12 inicial) — dia estudado da conta, em qualquer idioma (tabela `study_days`, PK `user_id, day`, [ADR 0020](adr/0020-study-days-recorded.md)).
- `day` (data no fuso da conta, F-26; antes dela, de Brasília), `activity_count` (notas e frases avaliadas; desfazer a nota subtrai, e com zero a linha é apagada). Não depende de cartões nem rodadas: excluir um termo ou uma rodada mantém o dia. Ofensiva e recorde são derivados na leitura.

**PronunciationAttempt**
- `card_id` (opcional) e/ou `video_segment_id` (opcional)
- `reference_text`
- `recording_asset_id`
- `transcript` (resultado do STT)
- `scores` (JSON: accuracy, fluency, completeness, prosody, notas por palavra/fonema)
- `overall_score`
- `feedback_pt` (texto do LLM)
- `provider`

**PracticeRound** (F-20, **implementado na E5**) — uma rodada de prática, criada só quando a primeira tentativa é avaliada com sucesso.
- `user_id`, `language` (F-21: o dos termos da rodada, todos do mesmo idioma), `created_at`. Os termos da rodada não mudam depois do primeiro envio.

**PracticeRoundTerm** — os termos sorteados da rodada (1 a 4).
- `round_id`, `position` (1 a 4, ordem de exibição e número no prompt), `term_id` (nulo se o termo for excluído ou absorvido numa fusão), `term_text` (texto do termo no sorteio, mantido se o termo for editado). Único por (`round_id`, `term_id`).

**PracticeAttempt** — cada envio avaliado da rodada.
- `round_id`, `text` (até 400 caracteres), `evaluation` (JSON da avaliação, §11.3), `naturalness` (cópia para a lista), `suggested_text` (base do áudio, achado pelo texto em `AudioClip`), `prompt_version`, `created_at`.
- Gravação atual, todas nulas ou todas preenchidas: `recording_id` (único; regravar troca o id), `recording_mime_type` (`audio/mp4`, `audio/webm`, `audio/ogg`), `recording_size_bytes`, `recorded_at`. Arquivo em `recordings/{user_id}/{recording_id}.{ext}` (chave derivada).
- Excluir a rodada apaga tentativas e gravações; o áudio da versão sugerida sai pela reconciliação da E4. As chamadas de avaliação entram em `provider_call_logs` com `operation` `evaluate_sentence` ou `evaluate_sentence_repair` e `term_id` nulo.

**Tag** — tags livres do usuário (N:N com Term).

**Job** — rastreio de tarefas assíncronas (se a fila não oferecer isso nativamente). **Não criado na E2:** o termo é o próprio item da fila ([ADR 0014](adr/0014-postgres-queue-and-worker-service.md)).
- `type`, `status`, `attempts`, `last_error`, `payload`, `scheduled_at`, `finished_at`

**ProviderCallLog** — observabilidade e custos.
- `user_id`, `term_id`, `processing_id`, `provider`, `model`, `operation`, `input_tokens`, `output_tokens`, `latency_ms`, `estimated_cost_usd`, `success`, `error_code`, `error_message`, `processing_outcome`

**LearnerProfile** — modelo do aprendiz (1:1 com User; F-19).
- `user_id`
- `estimated_vocab_size`, `current_frequency_band`, `estimated_cefr`
- `level_history` (série temporal; pode virar tabela própria)
- `interests`, `accent` (podem migrar de `User.settings`)

**KnownWord** — lema conhecido pelo usuário.
- `profile_id`, `lemma`
- `source` (enum: self_marked, placement_test, mastered_card, journal_usage, imported)
- `confidence` (0–1), `first_known_at`
- Único por (`profile_id`, `lemma`)

**KnowledgeEvent** — log imutável de alterações no modelo do aprendiz.
- `profile_id`, `event_type` (ex.: marked_known, skipped, added_to_study, placement_result, used_correctly, error_detected), `payload`, `occurred_at`

**Video** (F-17)
- `user_id`, `source_type` (enum: upload, youtube), `source_url`, `youtube_video_id`, `media_asset_id`
- `title`, `duration_seconds`
- `status` (enum: pending, transcribing, segmenting, extracting, ready, failed)
- `transcript_source` (enum: transcription_provider, youtube_captions, manual)

**VideoSegment**
- `video_id`, `index`, `start_ms`, `end_ms`, `text`
- `words` (JSON com timestamps por palavra)
- `edited_by_user` (bool)

**TermCandidate** — termo sugerido pela extração (F-17.3).
- `video_id`, `segment_id`, `lemma`, `surface_text`, `term_type`
- `score`, `reason` (justificativa curta da IA)
- `status` (enum: suggested, accepted, rejected, known)

**JournalEntry** (F-18)
- `user_id`, `entry_date`, `title`, `prompt`
- `input_type` (enum: text, audio)
- `original_text` (imutável; para áudio, a transcrição), `audio_asset_id`
- `version`, `parent_entry_id` (versões editadas apontam para a original)

**JournalEvaluation** — uma entrada pode ter várias avaliações (reavaliações).
- `entry_id`
- `rewritten_text`, `top_feedback_pt` (até 3 pontos)
- `corrections` (JSON categorizado: categoria, trecho original, correção, explicação)
- `term_suggestions`, `terms_used_correctly`
- `metrics` (JSON: word_count, avg_sentence_length, mtld, rare_word_ratio, errors_per_100_words por categoria, wpm, long_pauses, notas de pronúncia)
- `estimated_cefr`
- `provider`, `model`, `prompt_version`, `metrics_version`, `evaluated_at`

**ErrorPattern** (F-18)
- `user_id`, `category`, `description_pt`
- `example_wrong`, `example_correct`
- `occurrence_count`, `source_entry_ids`, `first_seen_at`, `last_seen_at`
- `status` (enum: detected, confirmed, dismissed)

## 10. Repetição espaçada (FSRS)

### 10.1 Por que FSRS

FSRS (Free Spaced Repetition Scheduler) é um algoritmo moderno de repetição espaçada, open source, adotado pelo Anki, que modela a memória com parâmetros de **estabilidade**, **dificuldade** e **recuperabilidade**. É mais preciso que o SM-2 clássico e possui implementação oficial em Python.

### 10.2 Regras de integração

- Encapsular a biblioteca atrás do port `Scheduler`, para isolar o domínio de mudanças na API da lib.
- O backend é a **fonte única da verdade** do agendamento. O frontend nunca calcula intervalos.
- Ratings: Again (1), Hard (2), Good (3), Easy (4).
- **Retenção desejada** configurável (padrão sugerido: 0,90).
- Persistir o estado completo do cartão e um `ReviewLog` por revisão, permitindo otimização futura dos parâmetros FSRS com o histórico real do usuário.

### 10.3 Classificação de domínio (F-07)

Implementada na E3 (RN-013 e RN-014 do [FRD](spaced-repetition/frd-spaced-repetition.md)). O estado é derivado a cada leitura, nunca gravado ([ADR 0016](adr/0016-review-scheduling-and-session.md)); vale a primeira regra que se aplica:

1. `new`: o cartão nunca recebeu nota (`reps = 0`).
2. `mastered`: estabilidade ≥ limiar (padrão **60 dias**, configurável de 14 a 365) e fora do reaprendizado.
3. `leech`: `lapses` ≥ limiar (padrão **5**, configurável de 2 a 20).
4. `learning`: fase de aprendizado ou reaprendizado.
5. `review`: demais casos.

- Suspender não altera o estado; a interface mostra "Suspenso" no lugar do rótulo.
- Mudar um limiar reclassifica todos os termos na hora.
- Barras de força (5 posições) pela estabilidade, em frações do limiar de `mastered` (L/60, 7L/60, 21L/60, L), sempre ao lado do rótulo de texto.
- **Leech:** o verso do cartão mostra um aviso com link para o detalhe e botão Suspender; o app **nunca suspende sozinho**. Ações de reforço por IA (nova mnemônica, imagem, frases) ficam para entregas futuras (F-04).

### 10.4 Ratings automáticos

- **Cloze:** errado → Again; certo após dica → Hard; certo → Good; certo muito rápido (limiar de tempo) → Easy. Valores a calibrar. **Implementado na F-08** sem o Easy por rapidez: outra forma do termo ou um erro de digitação → Hard; nos passos de aprendizado, Hard sugerido vira Good. Múltipla escolha: errou → Again; acertou → Hard (Good nos passos). A nota é sugerida, não gravada sozinha.
- **Escrita:** mapeamento a partir da avaliação da IA (uso correto do termo é o critério principal; erros gramaticais alheios ao termo penalizam menos).
- **Pronúncia:** ver seção 12.4.
- O usuário pode sempre sobrescrever o rating automático.

### 10.5 Montagem da sessão diária

1. Buscar cartões vencidos (`due_at <= agora`), ordenados por atraso relativo.
2. Respeitar limite diário de revisões.
3. Adicionar cartões novos até o limite diário de novos.
4. Intercalar habilidades (significado e pronúncia) e evitar dois cartões do mesmo termo em sequência.
5. Escolher o tipo de exercício conforme a estabilidade do cartão (F-08).

**Implementado na E3** (só cartões de significado e exercício de reconhecimento; regras completas nas RN-001 a RN-010 do [FRD](spaced-repetition/frd-spaced-repetition.md)):

- **Sem estado no servidor:** cada resposta (sessão, nota, desfazer) recalcula a sessão a partir do banco e devolve o próximo cartão completo ([ADR 0016](adr/0016-review-scheduling-and-session.md)).
- **Ordem:** (1) passos de minutos vencidos, do mais antigo; (2) revisões vencidas (data no fuso da conta ≤ hoje), por atraso relativo ao intervalo; (3) novos intercalados uniformemente entre as revisões; (4) passos que vencem em até 20 min, antecipados quando não há outro cartão.
- **Novos:** termos que ficaram `ready` nos últimos 7 dias primeiro (do mais recente); depois por frequência, CEFR e antiguidade. Só entram se as revisões vencidas couberem no saldo do limite de revisões do dia.
- **Contadores do dia** (zeram à meia-noite no fuso da conta, F-26): novos = cartões novos com a primeira nota no dia, e as notas seguintes desse cartão no mesmo dia contam **só** no limite de novos; revisões = cartões distintos já fora de novo com nota no dia. Desfazer desconta. Passos de minutos contam no limite de revisões, mas não ficam bloqueados por ele.
- **Avalanche:** revisões vencidas acima do limite ficam para "Continuar revisando", que ignora o limite de revisões, mas não traz novos além do limite. Desde a repaginação, depois de um cartão extra os novos só aparecem em "Continuar revisando" até o dia seguinte.
- **Meta do dia** (repaginação): cartões distintos da fila do dia, feitos e restantes, por idioma; os extras ficam fora ([ADR 0016](adr/0016-review-scheduling-and-session.md)).
- **Frente em rodízio:** frases de contexto das ocorrências; sem elas, frases da IA; sem nenhuma, só o termo. **Frases próprias não entram no rodízio.** Num termo capturado em português (F-24), as frases da IA se limitam aos sentidos pretendidos, quando há alguma. O verso destaca o sentido da frase (`occurrences.sense_index` ou `example_sentences.sense_index`) e mostra a tradução dela, seja de contexto (`occurrence_translations`) ou da IA; na múltipla escolha e na escuta, a tradução só chega ao revelar.

## 11. Integração com IA

### 11.1 Diretrizes gerais

- Toda chamada de LLM que retorna dados deve usar **saída estruturada** (JSON validado com Pydantic). Em caso de falha de validação: um retry com a mensagem de erro; persistindo, marcar como `failed`.
- Prompts versionados (`prompt_version`) e armazenados em arquivos dedicados no repositório (ex.: `app/adapters/llm/prompts/`), não espalhados pelo código.
- Incluir no prompt: nível do usuário, interesses, idioma nativo (pt-BR) e, quando houver, a frase de contexto.
- Cachear resultados: o mesmo termo + contexto não deve ser reprocessado sem pedido explícito.
- Temperatura baixa para enriquecimento (factual); um pouco mais alta para frases de exemplo (variedade).

### 11.2 Schema de enriquecimento

Implementado na E2 ([FRD](term-enrichment/frd-term-enrichment.md)) e separado por idioma na F-21 (`domain/enrichment_schema.py`, [FRD](multi-language/frd-multi-language.md)): uma base comum e campos específicos de cada idioma. Resposta da IA para um termo reconhecido em inglês:

```json
{
  "recognized": true,
  "canonical_form": "give up",
  "is_spelling_correction": false,
  "term_type": "phrasal_verb",
  "ipa_us": "/ɡɪv ʌp/",
  "senses": [
    { "part_of_speech": "verb", "definition": "to stop trying to do something", "definition_pt": "parar de tentar fazer algo", "translation_pt": "desistir", "is_common": true },
    { "part_of_speech": "verb", "definition": "to stop a habit", "definition_pt": "abandonar um hábito", "translation_pt": "largar (um hábito)", "is_common": true }
  ],
  "occurrence_senses": [{ "occurrence": 1, "sense": 1 }],
  "inflections": ["gives up", "gave up", "given up", "giving up"],
  "register": "neutral",
  "cefr_level": "A2",
  "frequency": "very_common",
  "collocations": ["give up hope", "never give up", "give up on someone"],
  "synonyms": ["quit", "abandon"],
  "antonyms": ["persist", "keep going"],
  "common_confusions": [
    { "term": "give in", "explanation_pt": "\"give in\" é ceder a uma pressão; \"give up\" é desistir de tentar." }
  ],
  "example_sentences": [
    { "text": "Don't give up on the bug; check the logs again.", "translation_pt": "Não desista do bug; confira os logs de novo.", "used_form": "give up" }
  ]
}
```

- **Sentidos em lista:** 1 a 5 sentidos comuns (`is_common`); um sentido incomum só entra se alguma ocorrência o usar. `occurrence_senses` liga cada ocorrência com frase de contexto ou com sentido pretendido a um sentido e vira `occurrences.sense_index`. O sentido pretendido (F-24) entra no prompt numa seção extra, anexada só nesses casos; um que não se encaixe em nenhum sentido fica sem associação.
- **Lema:** `canonical_form` substitui o texto do termo; se colidir com outro termo, o app propõe a fusão (`merge_target_id`).
- **Frases de exemplo:** 3 a 5, gravadas em `example_sentences`, cada uma com a forma usada (`used_form`), que precisa aparecer literalmente na frase.
- **Por idioma (F-21):** a base comum é a de cima sem `ipa_us` e `inflections`, que são do inglês. O coreano tem `romanization`, `speech_forms` (`informal`, `polite`, `formal` e os passados `informal_past`, `polite_past`, `formal_past`; passados só em verbos e adjetivos; nulo em substantivos; payloads anteriores ao prompt v4 têm `conjugations`, ignorado na leitura) e `speech_level` (`informal_banmal`, `polite`, `honorific`; nulo quando não se aplica) e não aceita `phrasal_verb`. `definition` é a definição no idioma estudado e `definition_pt` a de pt-BR (nula nos termos enriquecidos antes da F-21); a API calcula a definição exibida pelo nível do idioma. Um termo coreano sem Hangul só pode voltar não reconhecido.
- `term_enrichments.payload` guarda o objeto sem `recognized`, `is_spelling_correction`, `occurrence_senses` e `example_sentences`.
- **Fora do schema por ora:** `is_imageable`, `image_prompt` e `mnemonic_pt` (F-04, Fase 3).

### 11.3 Outras chamadas de LLM

- **Busca a partir do português (F-24, implementada):** prompt `suggest_term.v1` por idioma; recebe o texto em português, delimitado como dado. Retorna `{ outcome: suggestions|unrecognized|full_sentence, suggestions[≤3]{expression, explanation_pt, distinction_pt} }`, com `romanization` e `speech_level` no coreano, validado no domínio. Síncrona na API, no máximo 2 chamadas por busca ([ADR 0015](adr/0015-llm-provider-gemini.md)). Operações `suggest_term` e `suggest_term_repair` em `provider_call_logs`, com `term_id` nulo.
- **Geração de frases para cloze sob demanda:** recebe termo + significado-alvo + nível; retorna frase com marcação da lacuna e respostas aceitas.
- **Avaliação de frase escrita (F-08.4):** recebe termo, significado-alvo e frase do usuário; retorna `{ uses_term_correctly, grammar_issues[], naturalness_score, corrected_sentence, feedback_pt }`.
- **Avaliação de frase com vários termos (F-20, implementada na E5):** prompt `evaluate_sentence.v1`; recebe o nível CEFR, os termos numerados com os sentidos do enriquecimento (referência, não restrição) e o texto do aprendiz entre delimitadores, tratado como dado. Retorna `{ terms[{term, verdict: good|awkward|wrong, sense_used, explanation_pt}], corrections[≤3]{original, corrected, explanation_pt}, suggested_text, naturalness: natural|awkward|forced, comment_pt }`, validado no domínio (`explanation_pt` obrigatório quando o veredito não é `good`; correções vazias se o texto estiver certo). Síncrona na API, no máximo 2 chamadas por envio ([ADR 0015](adr/0015-llm-provider-gemini.md)). Pode servir de base para a F-08.4 (um termo só).
- **Feedback de pronúncia (F-09):** recebe as notas técnicas da API de pronúncia; retorna explicação didática em pt-BR com no máximo 2–3 pontos prioritários e dicas articulatórias.
- **Reforço de leech:** gera explicação alternativa, nova mnemônica e novas frases.
- **Ressegmentação de transcrição (F-17.1):** recebe palavras com timestamps; retorna limites de frases.
- **Identificação e ranqueamento de termos em vídeo (F-17.3):** recebe transcrição e lista de candidatos pré-filtrada; retorna expressões de várias palavras e ranking com justificativa curta.
- **Avaliação de diário (F-18):** retorna `{ rewritten_text, top_feedback_pt[≤3], corrections[{category, original, corrected, explanation_pt}], term_suggestions[], terms_used_correctly[], error_patterns[], estimated_cefr }`. As métricas objetivas **não** são calculadas pelo LLM.
- **Temas de diário (F-18):** sugere temas que favoreçam o uso de termos em aprendizado.

## 12. Pipeline de áudio e pronúncia

### 12.1 Gravação no cliente

- `MediaRecorder` API. Atenção: **o formato varia por navegador** (Chrome/Firefox tipicamente gravam WebM/Opus; Safari, inclusive iOS, tipicamente MP4/AAC). Detectar o `mimeType` suportado e enviá-lo junto com o upload.
- Acesso ao microfone exige contexto seguro (HTTPS ou localhost).
- Limitar duração máxima da gravação (ex.: 15 s para frases).
- Reprodução local imediata via `Blob URL`, sem depender do servidor (F-10).
- **Verificado na E5** (F-20; [blueprint](sentence-production/blueprint-sentence-production.md), §1.3): o cliente escolhe o primeiro tipo suportado entre `audio/mp4`, `audio/webm;codecs=opus` e `audio/webm`, a 64 kbps, com limite de 30 s; o Safari do iOS grava MP4/AAC (WebM/Opus só a partir do iOS 18.4) e o Chrome grava WebM/Opus. O arquivo é guardado como veio, sem conversão; WebM gravado no desktop toca no iPhone a partir do iOS 17.4. Na PWA instalada do iOS, a permissão do microfone é pedida a cada abertura do app e o microfone para quando o app vai para segundo plano. Na E5, a gravação é ouvida pelo servidor (URL da gravação salva), não por `Blob URL`.

### 12.2 Processamento no servidor

1. Receber o arquivo e salvar o original no storage (para playback e histórico).
2. Converter com `ffmpeg` para o formato exigido pelo avaliador (tipicamente WAV PCM 16 kHz mono; confirmar na documentação do provedor escolhido).
3. Enviar para avaliação de pronúncia com o texto de referência.
4. Opcionalmente, transcrever com STT para medir inteligibilidade de forma independente.

### 12.3 Métricas

- **Inteligibilidade:** similaridade entre transcrição e texto esperado (ex.: word error rate).
- **Precisão, fluência, completude e prosódia:** conforme retornado pelo avaliador.
- **Detalhe por palavra/fonema:** usado para destacar erros na interface.

### 12.4 Mapeamento nota → rating (proposta inicial)

| Nota geral (0–100) | Rating |
|---|---|
| < 60 | Again |
| 60–74 | Hard |
| 75–89 | Good |
| ≥ 90 | Easy |

Limiares configuráveis e a calibrar com uso real.

### 12.5 Áudio longo (vídeos e diário)

- Transcrição com timestamps por palavra; dividir arquivos longos em partes (chunking) respeitando os limites do provedor.
- Diário em áudio: avaliação de pronúncia sem roteiro quando suportada; caso contrário, apenas métricas próprias e avaliação do texto transcrito.
- Métricas de fluência calculadas a partir dos timestamps: palavras por minuto e pausas longas (limiar configurável, ex.: > 700 ms).
- Durações máximas configuráveis para vídeos e entradas de diário.

## 13. API (rascunho)

> REST, JSON, prefixo `/api/v1`. Nomes e formatos são indicativos.

**Termos**
- `POST /terms` — cria termo (com ocorrência opcional).
- `POST /terms/bulk` — importação em lote.
- `POST /terms/suggestions` — **(F-24)** sugestões no idioma ativo para um texto em português; não grava termo. `409 daily_limit_reached` ou `ai_paused` quando o limite impede.
- `POST /terms/from-portuguese` — **(F-24)** salva a sugestão escolhida no idioma da busca; termo que já existe volta com `created: false`, sem mudar.
- `GET /terms` — lista com filtros (`mastery`, `term_type`, `tag`, `q`, `source`), paginação.
- `GET /terms/{id}` — detalhe completo.
- `PATCH /terms/{id}` — edita campos/enriquecimento.
- `DELETE /terms/{id}`
- `POST /terms/{id}/occurrences` — adiciona ocorrência.
- `POST /terms/{id}/re-enrich` — reprocessa enriquecimento.
- `POST /terms/{id}/image/regenerate`
- `POST /terms/{id}/image` — upload de imagem própria.

**Revisão**
- `GET /review/session?extend=false` — **(E3)** resumo do dia (totais, além do limite, feitos hoje, previsão de amanhã) e o próximo cartão completo (frente com marcação, verso, prévia dos intervalos de cada nota); `extend=true` é o "Continuar revisando". Na E4, com exercício definido e mídias pré-assinadas.
- `POST /cards/{id}/reviews` — **(E3)** grava a nota (`rating`, `duration_ms`, `version`, `extend`); devolve o id do registro e a sessão recalculada. `409 card_stale` se o cartão mudou desde a apresentação.
- `POST /reviews/{id}/undo` — **(E3)** desfaz a última nota do cartão e devolve a sessão com o cartão restaurado. `409 undo_unavailable` se não for mais possível.
- `POST /cards/{id}/cloze` — gera exercício de lacuna sob demanda.
- `POST /cards/{id}/writing-evaluation` — avalia frase escrita.
- `POST /cards/{id}/pronunciation-attempts` — upload de áudio; retorna notas e feedback.
- `GET /cards/{id}/pronunciation-attempts` — histórico de gravações.
- `PATCH /cards/{id}` — **(E3)** suspender/reativar (`suspended`); a versão só muda quando o valor muda.
- `GET /terms?mastery=` e `GET /terms/{id}` — **(E3)** filtro por domínio (`new`, `learning`, `review`, `mastered`, `leech`, `suspended`, `no_card`) e bloco `review` (domínio, força, próxima revisão, lapsos) em cada termo.

**Telas do frontend (E3, atualizadas na repaginação):** `/` = Início (ofensiva, meta do dia, vocabulário por estado; sem termos, os três primeiros passos), `/streak` = calendário da ofensiva, `/review?extend` = sessão em modo foco, sem navegação, `/terms` = lista, `/terms/:id` = detalhe, `/capture` = captura, `/import` = importação, `/settings` = configurações. Navegação por barra inferior no celular e menu lateral a partir de 1024 px, com o número de cartões em "Revisar".

**Modelo do aprendiz (F-19)**
- `GET /learner-profile`

**Vídeos (F-17)**
- `POST /videos` — upload ou URL do YouTube.
- `GET /videos`, `GET /videos/{id}`, `DELETE /videos/{id}`
- `GET /videos/{id}/segments`, `PATCH /videos/{id}/segments/{segment_id}`
- `POST /videos/{id}/segments/{segment_id}/pronunciation-attempts`
- `POST /videos/{id}/segments/{segment_id}/dictation` — avalia ditado.
- `GET /videos/{id}/term-candidates`, `POST /videos/{id}/term-candidates/decisions`

**Diário (F-18)**
- `POST /journal` — texto ou áudio.
- `GET /journal`, `GET /journal/{id}`, `DELETE /journal/{id}`
- `POST /journal/{id}/versions` — nova versão editada.
- `POST /journal/{id}/evaluate` — (re)avalia uma entrada.
- `GET /journal/prompts` — sugestões de tema.
- `GET /journal/progress?from=&to=` — dados do relatório de evolução.
- `POST /journal/re-evaluations` — reavaliação em lote (retorna custo estimado; exige confirmação).
- `GET /error-patterns`, `PATCH /error-patterns/{id}` — confirmar ou descartar padrão.

**Prática de frases (F-20, E5)**
- `POST /practice/draws` — sorteia termos (`count`, `exclude_term_ids`); nada é gravado.
- `POST /practice/attempts` — avalia a frase na requisição; o primeiro envio cria a rodada (`term_ids`), os seguintes usam `round_id`. Devolve a avaliação e o áudio da versão sugerida.
- `GET /practice/rounds`, `GET /practice/rounds/{id}`, `DELETE /practice/rounds/{id}` — histórico, detalhe e exclusão (com as gravações).
- `PUT /practice/attempts/{id}/recording` (corpo binário cru) e `GET /practice/recordings/{id}` — gravação da tentativa.
- `GET /terms/{id}` ganhou `practice_rounds` (seção "Frases que você escreveu").

**Telas do frontend (E5):** `/practice` = Praticar, `/practice/history` = histórico, `/practice/rounds/:id` = detalhe da rodada.

**Idiomas (F-21)**
- `GET /languages` — idioma ativo, idiomas em estudo (com o número de cartões a revisar hoje) e idiomas disponíveis.
- `POST /languages` — adiciona um idioma (`language`, `cefr_level` opcional, padrão A1); `409 language_already_studied`.
- `PUT /languages/active` — troca o idioma ativo; `422 language_not_studied`.
- Listas, captura, sessão de revisão e sorteio da prática usam o idioma ativo; `GET/PUT /settings` ganhou o bloco `language` (nível e limites do idioma ativo). O detalhe do termo traz `language`, `pronunciation`, `display_definition` e os campos específicos do idioma.

**Lembretes (F-25)**
- `GET /reminders` — situação dos lembretes, horário, oferta a mostrar e chave pública do Web Push.
- `POST /reminders/offers` — registra a oferta mostrada.
- `PUT /reminders/device` — registra o aparelho na sessão atual; `activate` liga os lembretes.
- `GET/PUT /settings` ganhou `reminders_enabled` e `reminder_time`.

**Progresso (F-12 inicial)**
- `GET /progress` — ofensiva, recorde, total de dias e a faixa de 7 dias do cartão; da conta, não muda com o idioma ativo.
- `GET /progress/calendar?month=AAAA-MM` — dias estudados do mês.
- `GET /terms/counts` — termos do idioma ativo por filtro da lista.
- O `summary` da sessão, da nota e do desfazer ganhou `goal` (`done`, `total`, `remaining`, `beyond`), `answers_today` e `correct_today`; em `GET /languages`, `due_count` é o `goal.remaining` de cada idioma.
- `GET /terms`: `q` procura também na tradução principal, e `items[].review` traz `due_in_days`.

**Outros**
- `GET /stats` — dados do painel.
- `GET/PATCH /settings`
- `GET /export?format=json|anki`
- `GET /jobs/{id}` — status de tarefa assíncrona.
- `GET /health`

## 14. Roadmap por fases

> As Fases 0 e 1 (MVP) e os ciclos seguintes estão detalhados em [`docs/delivery-plan.md`](delivery-plan.md). Decisão: o deploy em produção acontece desde a E0 (não mais apenas na Fase 5).
>
> Ideias que ainda não fazem parte do escopo nem do roadmap ficam em [`docs/ideas.md`](ideas.md).

### Fase 0 — Fundação
- Monorepo, docker-compose de dev só com Postgres, CI com lint, tipos e testes, deploy automático em produção (detalhes na E0 do [`delivery-plan.md`](delivery-plan.md) e na [especificação do scaffolding](scaffolding-specification.md)).
- Backend FastAPI com estrutura de camadas, config, logging, migrações.
- Frontend Vite + React + TS, client gerado do OpenAPI, roteamento, layout base, PWA básica.
- Autenticação simples.
- MinIO, Redis/fila e os ports e fakes de provedores externos **não** entram aqui: cada um chega na entrega que o usa (E2, E4...).

### Fase 1 — MVP (ciclo principal funcionando) — ✅ concluída em 2026-12-23
- F-01 captura individual e em lote (sem extensão).
- F-02 enriquecimento por LLM (assíncrono).
- F-03 frases de exemplo.
- F-06 FSRS com cartão de **significado**.
- F-07 classificação de domínio.
- F-08 exercícios de **reconhecimento** e **lacuna**, e também **múltipla escolha** e **escuta**, numa escada por estabilidade (implementada em 2026-12-16).
- F-11 TTS para termo e frases.
- F-13 lista e detalhe de termos.
- F-20 frases com termos sorteados (escrita, gravação e reprodução da própria voz; avaliação do áudio na Fase 2).
- F-21 vários idiomas de estudo (inglês e coreano), antes do bloco em espera da F-08.
- F-12 inicial (ofensiva, meta do dia, contagens) e a identidade Nexo, na repaginação.

**Critério de pronto do MVP:** o usuário consegue colar a lista de palavras que já possui, ver os termos enriquecidos e fazer sessões diárias de revisão com agendamento FSRS.

### Próximos ciclos (2026-12-23)

Têm prioridade sobre as Fases 2 a 5, que ficam como catálogo. Escopo e ordem no [`delivery-plan.md`](delivery-plan.md#depois-do-mvp).

- **Ciclo 1 — Beta fechado:** correções e ajustes de experiência, domínio Nexo, F-25, F-26, F-27, F-22, F-23 e F-24.
- **Ciclo 2 — Prática com conteúdo e produção:** YouTube (I-01), frases do dia a dia (I-22), histórias (F-15), diário em texto (F-18), fala gravada (I-10) e conversação com IA (I-15).

### Fase 2 — Pronúncia
- F-09 avaliação de pronúncia (palavra e frase) com cartão de **pronúncia** no FSRS.
- F-10 gravação, playback, comparação lado a lado, velocidade reduzida, histórico.
- F-20, segunda etapa: avaliação da frase gravada (transcrição e pronúncia) e frase só falada, reaproveitando F-09 e F-10.
- Feedback didático em pt-BR.
- F-18 diário em **texto**, com avaliação, correções e métricas objetivas.

### Fase 3 — Enriquecimento visual e contexto
- F-04 imagens e mnemônicas.
- F-05 vídeo de origem com timestamp + links externos.
- F-08 exercício de **produção escrita** de um termo (a escuta foi antecipada para a escada do MVP; a F-20 já cobre a escrita com vários termos).
- F-10 modo shadowing.
- F-12 painel de estatísticas (ofensiva, meta do dia, contagens e % de acertos foram antecipadas para a repaginação).
- F-18 diário em **áudio**, padrões de erro, cartões de correção e relatório de evolução.

### Fase 4 — Estúdio de vídeo
- F-17.1 ingestão por **upload** (transcrição com timestamps e segmentação).
- F-17.2 modos: legenda interativa, shadowing guiado, ditado e loop de trecho.
- F-17.3 extração de termos para o nível do usuário.
- F-17.1 suporte a YouTube (player oficial), com a estratégia de transcrição definida na questão em aberto 13.
- F-17.2 legenda progressiva.

### Fase 5 — Conveniência e expansão
- Web Share Target (PWA).
- Extensão de navegador para captura no YouTube.
- F-15 histórias com múltiplos termos.
- Otimização de parâmetros FSRS com histórico próprio.
- Preparação para publicação (deploy, domínio, backups). A ser detalhado em documento próprio.

## 15. Questões em aberto

1. **Nome definitivo do projeto.** "Nexo" segue provisório; verificar marca antes de qualquer uso comercial (já existe uma Nexo, de criptomoedas). O beta usa o subdomínio `nexo.gbs-software.com.br`.
2. ~~**Autenticação:** senha única com sessão, magic link por e-mail ou provedor OAuth?~~ **Resolvida:** e-mail + senha (Argon2) com sessão server-side em cookie `HttpOnly` ([ADR 0003](adr/0003-auth-password-server-side-sessions.md)).
3. ~~**Hospedagem:** onde rodar backend, worker, banco e storage (priorizando camadas gratuitas ou baratas)?~~ **Resolvida:** VPS Hostinger (Brasil) com Docker Compose e Caddy; Postgres em container com backup externo ([ADR 0001](adr/0001-hosting-vps-compose-caddy.md), [ADR 0002](adr/0002-postgres-on-vps-with-offsite-backup.md)). Storage de arquivos: **resolvido para o áudio na E4** (volume na VPS, [ADR 0018](adr/0018-audio-storage-vps-volume.md)); imagens e vídeos reavaliam quando chegarem.
4. ~~**Fila de jobs:** `arq` + Redis ou fila em tabela do Postgres (menos infraestrutura)?~~ **Resolvida:** fila no Postgres, com o próprio termo como item, e serviço `worker` ([ADR 0014](adr/0014-postgres-queue-and-worker-service.md)).
5. ~~**Provedor de LLM** principal e modelo a usar em cada operação (custo × qualidade).~~ **Resolvida para o enriquecimento:** Gemini pago por uso, `gemini-3.5-flash-lite` ([ADR 0015](adr/0015-llm-provider-gemini.md)). Outras operações (E3+) reavaliam o modelo.
6. **Provedor de avaliação de pronúncia:** confirmar Azure (verificar limites da camada gratuita e suporte a prosódia) ou alternativa.
7. ~~**Sotaque de referência:** americano apenas, ou permitir britânico?~~ **Resolvida (E4):** americano apenas, sem opção de troca; voz única definida pelo operador ([ADR 0017](adr/0017-tts-google-cloud-chirp3.md)).
8. **Nível do usuário:** autodeclarado nas configurações, ou estimado a partir dos termos e do desempenho?
9. ~~**Regra exata de progressão** entre tipos de exercício (limiares de estabilidade).~~ **Resolvida (F-08):** degrau derivado da estabilidade atual, sem histerese: abaixo de 7 dias, múltipla escolha; de 7 a 14, escuta alternando com reconhecimento; 14 ou mais, lacuna (era 21 até 2026-12-23). Limiares configuráveis ([ADR 0016](adr/0016-review-scheduling-and-session.md)).
10. ~~**Limiares** de `mastered`, `leech`~~ e de mapeamento de notas de pronúncia → rating. **Resolvida em parte (E3):** `mastered` = estabilidade ≥ 60 dias e `leech` = 5 lapsos, ambos configuráveis (§10.3). O mapeamento de pronúncia → rating segue aberto (Fase 2, §12.4).
11. **Retenção de gravações:** quantas manter por termo e por quanto tempo. **Resolvida em parte (E5):** na prática de frases, uma gravação por tentativa (regravar substitui), sem limpeza automática e fora do backup ([ADR 0018](adr/0018-audio-storage-vps-volume.md)). Gravações de pronúncia (F-09/F-10) e do diário reavaliam quando chegarem.
12. **Offline:** necessário revisar sem internet? (Impacta fortemente a arquitetura; por padrão, **não** no escopo.)
13. **Transcrição de vídeos do YouTube:** (a) apenas player oficial + transcrição colada manualmente; (b) biblioteca de terceiros para extrair transcrições; (c) download do áudio + transcrição própria. As opções (b) e (c) operam fora dos termos de uso do YouTube; a decisão é do usuário, e a implementação fica isolada no adapter `VideoTranscriptSource`.
14. ~~**Listas de frequência:** quais usar e confirmação das respectivas licenças.~~ **Fora do escopo** com a F-16 (2026-12-23); volta se a I-14 for retomada.
15. **Avaliação de pronúncia sem roteiro** para o diário em áudio: confirmar suporte e limites no provedor escolhido.
16. **Uso correto de termo no diário** deve contar como revisão no FSRS? Proposta inicial: não altera o agendamento automaticamente; apenas registra evidência no modelo do aprendiz.
17. **Critério para um padrão de erro virar cartão:** número mínimo de ocorrências e necessidade de confirmação.
18. **Durações máximas** de vídeos e de áudios do diário (controle de custo de transcrição).

## 16. Riscos e cuidados

| Risco | Mitigação |
|---|---|
| Alucinação da IA (significado, IPA ou exemplo incorretos) | Usar contexto original para desambiguar; permitir edição; mostrar fonte do dado; reprocessamento sob demanda. |
| Custos de API crescendo inesperadamente | Cache agressivo, `ProviderCallLog` com custo estimado, limites diários de geração, alertas simples. |
| Incompatibilidade de formatos de áudio entre navegadores | Conversão centralizada com ffmpeg no backend; testes com Chrome e Safari (iOS). |
| Mudanças na API da biblioteca FSRS | Isolar atrás do port `Scheduler`; fixar versão; testes cobrindo a integração. |
| Termos de uso de plataformas de vídeo | Limitar-se a links e embeds oficiais; não baixar/redistribuir conteúdo sem avaliação. |
| Vendor lock-in em provedores de IA | Ports/adapters para cada função; payloads armazenados em formato próprio. |
| Abandono do hábito por excesso de revisões | Limites diários, sessões curtas, possibilidade de suspender cartões. |
| Privacidade das gravações de voz | Storage privado, URLs assinadas com expiração curta, retenção configurável, exclusão sob demanda. |
| Termos de uso do YouTube ao obter transcrição ou áudio | Priorizar upload; adapter isolado e desativável; decisão explícita do usuário (questão 13). |
| Erros de transcrição contaminando a avaliação de pronúncia | Exibir e permitir editar o texto de referência antes da gravação. |
| Métricas de evolução distorcidas por troca de modelo ou prompt | Registrar modelo, versão do prompt e versão das métricas; reavaliar entradas antigas com o avaliador atual ao comparar períodos. |
| Estimativas de CEFR por LLM ruidosas | Tratar como tendência e combinar com métricas objetivas calculadas em código. |
| Diário com dados muito pessoais | Verificar retenção de dados dos provedores de IA; exclusão completa sob demanda. |

## 17. Diretrizes para agentes de IA

Instruções para qualquer agente que atuar neste projeto:

1. **Leia este documento inteiro antes de começar** e referencie funcionalidades pelos códigos `F-xx` em planos, commits e PRs.
2. **Respeite as fases do roadmap.** Não implemente funcionalidades de fases futuras sem pedido explícito. Prefira entregas pequenas e verticais (do banco à interface).
3. **Não tome decisões listadas como "questões em aberto"** sem confirmar com o usuário. Se for necessário avançar, escolha a opção mais simples e reversível e registre a decisão (ver item 10).
4. **Código em inglês**, comentários e documentação podem ser em português. Interface do usuário em pt-BR.
5. **Nunca exponha chaves de API** no frontend ou em código versionado. Use variáveis de ambiente e mantenha `.env.example` atualizado.
6. **Todo provedor externo deve ser acessado via port** (seção 8.2) e ter uma implementação fake para testes. Testes automatizados não podem chamar APIs pagas reais.
7. **Verifique a documentação atual** de bibliotecas e APIs externas (FSRS, provedores de IA, TTS, pronúncia) antes de implementar. Não confie apenas em conhecimento prévio, pois APIs mudam.
8. **Saídas de LLM sempre validadas** com Pydantic; prompts versionados e em arquivos dedicados.
9. **Testes:** domínio e casos de uso com testes unitários; endpoints com testes de integração; lógica de agendamento coberta por testes determinísticos (relógio injetável).
10. **Registre decisões arquiteturais** relevantes como ADRs curtos em `docs/adr/` (contexto, decisão, consequências).
11. **Mantenha este documento atualizado** quando decisões mudarem o escopo, a arquitetura ou o modelo de domínio.
12. **Priorize simplicidade:** é um projeto pessoal single-user. Evite infraestrutura e abstrações que não resolvam um problema real presente, mas mantenha `user_id` no modelo de dados.
13. **Métricas objetivas são calculadas em código**, não pelo LLM (contagens, MTLD, frequência, palavras por minuto). O LLM interpreta, corrige e explica.
14. **Dados originais do usuário são imutáveis** (textos e áudios do diário, gravações): edições e reavaliações geram novas versões ou novos registros.
15. **O modelo do aprendiz (F-19) é a fonte única** sobre o que o usuário sabe. Não crie listas paralelas de "palavras conhecidas" em outras funcionalidades.

## 18. Glossário

| Termo | Significado |
|---|---|
| **Termo** | Qualquer unidade de vocabulário: palavra, phrasal verb, expressão idiomática, colocação, gíria. |
| **Ocorrência** | Um encontro específico do usuário com o termo (frase, fonte, momento). |
| **Enriquecimento** | Conjunto de informações geradas pela IA sobre um termo. |
| **Cartão (Card)** | Unidade agendada de revisão para uma habilidade de um termo (significado ou pronúncia). |
| **SRS** | Spaced Repetition System — sistema de repetição espaçada. |
| **FSRS** | Free Spaced Repetition Scheduler — algoritmo de agendamento adotado. |
| **Estabilidade** | Estimativa, no FSRS, de quanto tempo a memória de um item dura. |
| **Lapso** | Erro em um cartão que já havia sido aprendido. |
| **Leech** | Cartão com muitos lapsos, que exige tratamento especial. |
| **Cloze** | Exercício de completar lacuna em uma frase. |
| **Shadowing** | Técnica de repetir imediatamente após ouvir um áudio, imitando ritmo e entonação. |
| **TTS / STT** | Text-to-speech / speech-to-text. |
| **IPA** | International Phonetic Alphabet — alfabeto fonético internacional. |
| **CEFR** | Quadro Europeu Comum de Referência para línguas (níveis A1 a C2). |
| **PWA** | Progressive Web App — aplicação web instalável em dispositivos. |
| **Lema** | Forma base de uma palavra ("gave", "giving" → "give"). |
| **Lematização** | Processo de reduzir palavras flexionadas ao seu lema. |
| **Faixa de frequência** | Grupo de palavras por posição no ranking de frequência (ex.: 1–1000, 1001–2000). |
| **Pseudopalavra** | Palavra inventada com aparência de inglês, usada para detectar superestimação em testes de vocabulário. |
| **MTLD** | Measure of Textual Lexical Diversity — métrica de diversidade lexical pouco sensível ao tamanho do texto. |
| **Ditado** | Exercício de ouvir um trecho e transcrever o que foi ouvido. |
| **Segmento** | Trecho de um vídeo correspondente a uma frase, com início e fim. |
| **Modelo do aprendiz** | Representação do que o usuário sabe (F-19). |
| **Padrão de erro** | Erro recorrente do usuário, detectado no diário (F-18). |
| **Avaliação sem roteiro** | Avaliação de pronúncia de fala livre, sem texto de referência. |
