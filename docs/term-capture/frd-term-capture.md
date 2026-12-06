# FRD — Captura e lista de termos (E1)

> Entrega **E1** do [plano de entregas](../delivery-plan.md#e1--captura-e-lista-de-termos). Funcionalidades: **F-01** (captura de termos) e **F-13 básico** (organização e navegação). Trilha leve: este FRD é a única especificação antes da implementação.

## 1. Visão Geral

O usuário anota termos em inglês (palavras, phrasal verbs, expressões) encontrados em vídeos e textos, mas as anotações ficam soltas e perdem o contexto. Esta entrega substitui essas anotações: o usuário registra cada termo em segundos, com a frase e a fonte em que o encontrou, importa a lista que já tem e consulta, edita e exclui o que registrou.

Não há IA nesta entrega. Os termos ficam guardados com contexto, prontos para o enriquecimento da E2. A entrega também coloca em funcionamento o backup externo do banco, pré-requisito para guardar dados reais.

**Conceitos:**

- **Termo**: a palavra ou expressão, registrada uma única vez por usuário. Guarda o texto e as notas do usuário (e, a partir da E2, o enriquecimento e os cartões).
- **Ocorrência**: cada vez que o usuário encontrou o termo. Guarda a forma exata em que apareceu, a frase de contexto, a fonte e a data. Um termo tem zero ou mais ocorrências.

## 2. Atores

| Ator | Papel |
|---|---|
| Usuário autenticado | Único ator. Captura, importa, consulta, edita e exclui os próprios termos e ocorrências. Só enxerga os próprios dados. |
| Operador (o mesmo usuário, no VPS) | Configura o backup e executa o teste de restore. |

## 3. Requisitos Funcionais

### Captura individual

**RF-001 — Capturar termo.** O usuário informa um termo e, opcionalmente, frase de contexto, URL da fonte, timestamp e notas (seção 5). Ao salvar:
- se não existir termo com o mesmo texto normalizado (RN-001), cria um termo novo (RN-004) e uma ocorrência;
- se existir, aplica RF-002.

Em ambos os casos, o formulário é limpo para a próxima captura e o usuário recebe confirmação.

**RF-002 — Capturar termo já existente.** Quando o termo capturado já existe:
- cria uma nova ocorrência no termo existente, mesmo que a captura não traga nenhum contexto (RN-005);
- se a captura trouxer notas, anexa-as às notas existentes (RN-006);
- não altera o texto exibido do termo (RN-003);
- exibe o aviso "Termo já existia; nova ocorrência adicionada", com link para o detalhe do termo.

**RF-003 — Acesso rápido à captura.** A captura fica acessível com um toque a partir de qualquer tela autenticada. A experiência prioriza o celular.

### Importação em lote

**RF-004 — Prévia da importação.** O usuário cola um texto com um termo por linha, no formato `termo` ou `termo | frase de contexto` (RN-007), e pode informar um link de origem comum ao lote (RN-013). O sistema exibe, sem salvar nada, cada linha classificada como:
- **novo**: o termo não existe e será criado;
- **já existe**: o termo existe e receberá uma nova ocorrência;
- **inválida**: a linha será ignorada, com o motivo (seção 7).

A prévia mostra os totais por classe e o link de origem como será salvo.

**RF-005 — Confirmar importação.** Ao confirmar a prévia, o sistema salva todas as linhas válidas, aplicando as mesmas regras da captura individual (RN-001 a RN-006). Linhas inválidas são ignoradas. Ao final, exibe o resumo: termos criados, ocorrências adicionadas a termos existentes e linhas ignoradas.

**RF-006 — Termo repetido no mesmo lote.** Linhas do mesmo lote com o mesmo texto normalizado resultam em um único termo, com uma ocorrência por linha.

### Lista de termos

**RF-007 — Listar termos.** Exibe os termos do usuário com o texto, a quantidade de ocorrências e a data de criação. A lista carrega de forma incremental (não exige carregar todos os termos de uma vez).

**RF-008 — Buscar.** Filtra a lista por um texto livre que é procurado, sem diferenciar maiúsculas e minúsculas, no texto do termo, nas frases de contexto das ocorrências e nas notas. O resultado lista termos (um termo aparece uma vez, mesmo que várias ocorrências casem).

**RF-009 — Ordenar.** O usuário escolhe a ordenação:
- **Mais recentes** (padrão): data de criação do termo, decrescente;
- **Visto por último**: data da ocorrência mais recente, decrescente (RN-010);
- **Alfabética**: texto do termo, A→Z;
- **Mais ocorrências**: quantidade de ocorrências, decrescente.

Busca e ordenação podem ser combinadas.

### Detalhe, edição e exclusão

**RF-010 — Ver detalhe do termo.** Exibe o texto, as notas e a lista de ocorrências (forma original, frase de contexto, fonte com link, timestamp e data de captura), da mais recente para a mais antiga.

**RF-011 — Editar termo.** O usuário pode alterar o texto e as notas do termo. Ao alterar o texto, o texto normalizado é recalculado; se colidir com outro termo do usuário, a edição é bloqueada (RN-008).

**RF-012 — Excluir termo.** Após confirmação ("Excluir *X* e suas *N* ocorrências?"), o termo e todas as suas ocorrências são excluídos definitivamente.

**RF-013 — Editar ocorrência.** O usuário pode alterar a frase de contexto, a URL da fonte e o timestamp de uma ocorrência, com as mesmas validações da captura.

**RF-014 — Excluir ocorrência.** Após confirmação, a ocorrência é excluída definitivamente. Excluir a última ocorrência é permitido; o termo continua existindo, sem ocorrências (RN-009).

### Backup

**RF-015 — Backup diário externo.** O banco de produção é copiado diariamente, criptografado, para um storage externo ao VPS, com retenção e alerta de falha, conforme a [spec §11.7](../scaffolding-specification.md#117-backup-e-restore-entra-na-e1) e o [ADR 0002](../adr/0002-postgres-on-vps-with-offsite-backup.md). O procedimento de restore fica documentado no runbook (`deploy/README.md`).

## 4. Regras de Negócio

**RN-001 — Normalização.** O texto normalizado de um termo é obtido aplicando, nesta ordem:
1. remover espaços nas pontas;
2. converter para minúsculas;
3. colapsar sequências de espaços internos em um único espaço;
4. unificar apóstrofos e aspas tipográficos com os equivalentes simples (`’` `‘` → `'`, `“` `”` → `"`);
5. remover pontuação nas pontas (ex.: `give up!` → `give up`, `"break a leg"` → `break a leg`), preservando a pontuação interna (`don't`, `well-known`);
6. remover o prefixo `to ` quando restar texto depois dele (`to give up` → `give up`; `to` sozinho permanece `to`).

Não há lematização: `gave up` e `give up` são termos distintos nesta entrega.

**RN-002 — Unicidade.** Cada usuário tem no máximo um termo por texto normalizado. Um termo cujo texto normalizado resulte vazio é inválido.

**RN-003 — Texto exibido.** O termo exibe o texto como digitado na primeira captura (apenas sem espaços nas pontas e com espaços internos colapsados). Capturas posteriores não o alteram; só a edição (RF-011) o altera.

**RN-004 — Estado e origem do termo novo.** Todo termo nasce com estado `pending` (aguardando o enriquecimento da E2) e sem tipo (`term_type` vazio). A origem é `manual` na captura individual e `bulk_import` na importação em lote. A origem é definida na criação e não muda quando o termo recebe novas ocorrências.

**RN-005 — Toda captura gera ocorrência.** Cada captura (individual ou linha de lote) cria exatamente uma ocorrência, com a forma original digitada (`original_text`, sem espaços nas pontas) e a data/hora da captura, mesmo sem frase, URL ou timestamp.

**RN-006 — Anexar notas.** Notas trazidas na captura de um termo existente são acrescentadas ao fim das notas atuais, separadas por uma linha em branco. Se o termo não tinha notas, passam a ser as notas dele. Nada é sobrescrito.

**RN-007 — Formato da linha do lote.** Linhas em branco (ou só com espaços) são ignoradas, sem contar como inválidas. A linha é dividida no **primeiro** `|`: o que vem antes é o termo; o que vem depois (sem espaços nas pontas) é a frase de contexto, que pode conter outros `|`. Frase vazia após o `|` equivale a não ter frase.

**RN-008 — Colisão na edição.** Se o novo texto de um termo normalizar para o texto normalizado de outro termo do usuário, a edição é recusada com a mensagem "Já existe o termo *Y*", com link para ele. Alterar apenas a grafia sem mudar o texto normalizado (ex.: `Give up` → `give up`) é permitido.

**RN-009 — Termo sem ocorrências.** Um termo pode existir sem ocorrências. A ocorrência é contexto; a existência do termo não depende dela.

**RN-010 — "Visto por último".** A data de "visto por último" de um termo é a maior data de captura entre as suas ocorrências; para termo sem ocorrências, é a data de criação do termo.

**RN-011 — Timestamp a partir da URL.** Se o timestamp não for informado e a URL for de vídeo do YouTube com o parâmetro `t` (ex.: `t=222`, `t=222s`, `t=3m42s`), o timestamp é preenchido a partir dela. Um timestamp informado explicitamente prevalece sobre o da URL.

**RN-012 — Isolamento por usuário.** Todas as operações consideram apenas os termos e ocorrências do usuário autenticado. Termo ou ocorrência de outro usuário é tratado como inexistente.

**RN-013 — Fonte comum ao lote.** O link de origem informado na importação vai para o `source_url` de todas as ocorrências criadas pelo lote. As ocorrências do lote ficam sem timestamp: num link do YouTube, o parâmetro `t` é removido do link salvo e não preenche o timestamp (RN-011 não se aplica), porque cada termo aparece num momento diferente do vídeo. Link inválido recusa a prévia e a confirmação inteiras.

## 5. Dados de Entrada

### Captura individual

| Campo | Tipo | Obrigatório | Validações | Destino |
|---|---|---|---|---|
| `term` | texto | Sim | 1 a 200 caracteres após remover espaços nas pontas; texto normalizado não vazio (RN-002) | Termo (`text`, `normalized_text`) e ocorrência (`original_text`) |
| `context_sentence` | texto | Não | Até 1000 caracteres | Ocorrência |
| `source_url` | texto (URL) | Não | Esquema `http` ou `https`; até 2048 caracteres | Ocorrência |
| `source_timestamp` | texto | Não | Formatos `ss`, `mm:ss` ou `h:mm:ss` (minutos e segundos de 0 a 59 quando há unidade maior); guardado em segundos | Ocorrência (`source_timestamp_seconds`) |
| `notes` | texto | Não | Até 2000 caracteres (no termo, após anexar: RN-006) | Termo |

Campos opcionais vazios (ou só com espaços) equivalem a não informados.

### Importação em lote

| Campo | Tipo | Obrigatório | Validações |
|---|---|---|---|
| Texto colado | texto multilinha | Sim | Até 1000 linhas não vazias; cada linha segue RN-007 e as validações de `term` e `context_sentence` acima |
| `source_url` | texto (URL) | Não | As validações de `source_url` acima; sem o `t` em links do YouTube (RN-013) |

### Edição

- **Termo**: `term` e `notes`, com as validações da captura.
- **Ocorrência**: `context_sentence`, `source_url` e `source_timestamp`, com as validações da captura. A forma original e a data de captura não são editáveis.

## 6. Estados e Transições

O estado do termo não muda nesta entrega: todo termo nasce e permanece `pending`. As transições `pending → enriching → ready | failed` pertencem à E2. O estado não é exibido na interface da E1.

Ciclo de vida das entidades:

| Entidade | Ação | Resultado |
|---|---|---|
| Termo | Captura/lote com texto normalizado inédito | Criado (`pending`, origem conforme RN-004) + 1 ocorrência |
| Termo | Captura/lote com texto normalizado existente | Inalterado (exceto notas anexadas) + 1 ocorrência |
| Termo | Edição de texto/notas | Atualizado, se não houver colisão (RN-008) |
| Termo | Exclusão confirmada | Excluído com todas as ocorrências |
| Ocorrência | Edição | Atualizada |
| Ocorrência | Exclusão confirmada | Excluída; o termo permanece (RN-009) |

## 7. Edge Cases e Tratamento de Erros

| Cenário | Comportamento | Mensagem ao usuário |
|---|---|---|
| Termo vazio ou só com espaços | Captura recusada | "Informe o termo." |
| Termo que normaliza para vazio (ex.: `!!!`) | Captura recusada | "O termo precisa ter ao menos uma letra ou número." |
| Campo acima do limite | Captura/edição recusada | "*Campo* aceita até *N* caracteres." |
| URL sem `http`/`https` ou malformada | Captura/edição recusada | "Informe uma URL começando com http:// ou https://." |
| Timestamp em formato inválido (ex.: `1:75`, `abc`) | Captura/edição recusada | "Use o formato ss, mm:ss ou h:mm:ss." |
| Notas anexadas excederiam o limite | Captura recusada; nada é salvo | "As notas do termo ultrapassariam 2000 caracteres. Edite as notas existentes." |
| Captura de termo existente | Nova ocorrência (RF-002) | "Termo já existia; nova ocorrência adicionada." + link |
| Duas capturas simultâneas do mesmo termo novo | Resulta em um único termo com duas ocorrências; nenhuma captura falha por duplicidade | Uma vê "termo criado", a outra "termo já existia" |
| Lote com mais de 1000 linhas não vazias | Prévia recusada | "O lote aceita até 1000 linhas. Divida a lista em partes." |
| Lote sem nenhuma linha válida | Confirmação indisponível | "Nenhuma linha válida para importar." |
| Linha do lote inválida (termo vazio, `| frase` sem termo, limite excedido) | Marcada como inválida na prévia, com o motivo; ignorada na confirmação | Motivo por linha |
| Dados mudaram entre a prévia e a confirmação (ex.: termo criado em outra aba) | A confirmação reaplica as regras sobre o estado atual; o resumo final reflete o que de fato aconteceu | Resumo final |
| Falha no meio da confirmação do lote | Nada é salvo (a importação é tudo ou nada para as linhas válidas) | "Não foi possível importar. Nenhum termo foi salvo; tente novamente." |
| Edição de texto que colide com outro termo | Edição recusada (RN-008) | "Já existe o termo *Y*." + link |
| Termo ou ocorrência inexistente (ou excluído em outra aba) | Operação recusada | "Termo não encontrado." / "Ocorrência não encontrada." |
| Busca sem resultados | Lista vazia | "Nenhum termo encontrado." |
| Lista vazia (nenhum termo ainda) | Estado vazio com atalho para captura e importação | "Você ainda não tem termos." |
| Sessão expirada durante a captura | Redireciona ao login (comportamento da E0) | Mensagem padrão de sessão expirada |

## 8. Fora do Escopo

- Enriquecimento por IA, cartões e revisão (E2 em diante); exibição do estado do termo.
- Seleção de `term_type` pelo usuário.
- Lematização ou unificação de variações (`gave up`/`give up`), que fica para a E2.
- Tags (F-13 completo).
- Filtros por estado, tipo, nível CEFR ou fonte; agrupamento por fonte.
- Adicionar ocorrência pela página de detalhe (o novo contexto entra recapturando o termo).
- Mesclar termos.
- Busca do título da página/vídeo a partir da URL (`source_title`).
- Separadores além de `|` no lote (ex.: tab).
- Timestamp por linha no lote.
- Web Share Target, extensão de navegador e exportação (F-14).
- Uso offline.

## 9. Premissas e Dependências

- **Dependências:** autenticação e sessão da E0; o modelo `Term`/`Occurrence` do [overview §9.2](../project-overview.md#92-entidades) (os campos de enriquecimento ficam sem uso).
- **Backup antes de dados reais:** a lista real do usuário só é importada depois que o backup diário estiver chegando ao storage externo e um restore de teste tiver funcionado.
- O volume esperado é de algumas centenas a cerca de mil termos na importação inicial, crescendo de forma lenta depois.

## 10. Critérios de Aceite

1. Capturar um termo pelo celular, com frase de contexto, leva poucos segundos e a captura responde em menos de 300 ms.
2. Capturar novamente um termo existente (inclusive com variações como `Give Up!` ou `to give up`) não cria duplicata: adiciona uma ocorrência e exibe o aviso com link.
3. A importação mostra a prévia classificada; após confirmar, a lista real do usuário é importada sem duplicatas e o resumo bate com a prévia.
4. A busca encontra um termo por palavra do termo, da frase de contexto ou das notas; as quatro ordenações funcionam combinadas com a busca.
5. Editar o texto de um termo para um texto que colide com outro é bloqueado com aviso; editar e excluir termos e ocorrências funciona com confirmação na exclusão.
6. O backup diário chega ao storage externo, um alerta dispara quando ele não acontece, e um restore de teste a partir dele funciona, **antes** da importação da lista real.

## 11. Questões em Aberto

1. ~~**Storage do backup:** Backblaze B2 ou Cloudflare R2.~~ **Resolvida:** Cloudflare R2, com retenção por lifecycle do bucket (ADR 0002, spec §11.7).
