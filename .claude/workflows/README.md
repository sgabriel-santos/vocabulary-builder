# Workflows do Claude Code

## `blueprint-sessions`

Implementa sessões de um blueprint de funcionalidade sem intervenção, uma após a outra. Para cada sessão: implementar, revisar, corrigir (se preciso) e commitar. Para na primeira escalada e devolve o motivo.

As regras de autonomia (quando o agente para, o que o commit pode conter, nada de push/PR/merge) estão no `CLAUDE.md`, seção "Execução autônoma de sessões". Este README não as repete.

### Quando usar

- Sessões marcadas como **autônoma** na tabela "Sessões de desenvolvimento" do blueprint (§7.1).
- O blueprint e o FRD já estão commitados, e a branch atual é a `feat/*` da entrega.
- Docker está ativo, porque o commit roda `just test`.
- A árvore de trabalho está limpa (`git status` sem nada): cada implementador confere isso antes de começar e para se houver arquivo modificado.

Não use em sessões **manuais** (infra, deploy, documentação, abertura do PR), nem quando o blueprint ainda tiver questão em aberto. Também não use quando a sessão depender de checagem que só você faz no navegador ou no celular antes de seguir para a próxima.

### Uso

```
/blueprint-sessions docs/<feature>/blueprint-<feature>.md 3 4 5 [--fix-medium] [--opus]
```

| Flag | Efeito | Quando |
|---|---|---|
| `--fix-medium` | Corrige também os achados médios da revisão, não só os críticos e altos | Sessões com regra de negócio sensível; custa uma rodada de correção a mais |
| `--opus` | Implementador no Opus em vez do Sonnet | Sessão com domínio delicado ou em que o Sonnet já tropeçou |

O resultado lista, por sessão, o hash, o modelo do implementador (`impl_model`), os desvios, as checagens manuais pendentes e os achados menores que não foram corrigidos.

### Fases e modelos

| Fase | Modelo | Por quê |
|---|---|---|
| Implementar | Sonnet (`--opus` troca) | É a fase mais longa e mais cara; o blueprint é detalhado o bastante para o Sonnet seguir |
| Revisar | Opus | Fase curta e só de leitura; é a barreira de qualidade sobre o trabalho do Sonnet |
| Corrigir | Sonnet | O escopo já vem definido pelos achados |
| Revisar de novo | Sonnet | Confere só os achados corrigidos, não a sessão inteira |
| Commitar | Haiku, esforço baixo | Trabalho mecânico: `git add` de tudo o que a sessão mudou, checks e mensagem a partir do resumo da sessão |

### Decisões de custo

Na E5 (sessões 1 a 7, 2026-12-09), tudo rodou no Opus e consumiu ~99% do limite de 5 horas do plano. A medição das transcrições (com o `token-usage.py` abaixo) mostrou:

| Papel | Agentes | Passos/agente | Fatia do custo |
|---|---|---|---|
| Implementar | 7 | 44 | 73% |
| Revisar | 7 | 12 | 18% |
| Commitar | 7 | 7 | 8% |

- **Cada passo reenvia todo o contexto do agente.** Um implementador com 44 passos paga o contexto acumulado 44 vezes, então o custo cresce com passos × tamanho do contexto.
- **Cada agente começa com ~41k tokens fixos** (prompt de sistema, ferramentas, `CLAUDE.md`/`AGENTS.md`, lista de skills e MCPs), cerca de 38% de toda a leitura de cache da execução. Parte disso vem de plugins e conectores da organização que este projeto não usa; desativá-los em `/plugin` e `/mcp` reduz essa base.
- **Os agentes liam o blueprint em pedaços às cegas** (110 KB na E5), e cada um relia as mesmas seções.

Mudanças de 2026-12-10:
- Um modelo por fase, como na tabela acima.
- Roteiro de leitura econômica no prompt: só a linha da sessão e as seções da "Leitura inicial", achadas por `grep -n '^#'`; nada de ler o blueprint, o overview ou a spec inteiros.
- A segunda revisão confere só os achados corrigidos.
- O commit não lê blueprint, FRD nem código.

Até a próxima execução, o Sonnet no implementador é um experimento: compare consumo e qualidade com a E5 antes de dar a escolha por definitiva.

### Medir uma execução

```
python3 .claude/workflows/token-usage.py            # execução mais recente deste projeto
python3 .claude/workflows/token-usage.py <dir>      # ~/.claude/projects/<projeto>/<sessão>/subagents/workflows/wf_*
```

Mostra, por agente e por papel, os passos, a leitura e a escrita de cache, a saída e um custo ponderado. A ponderação usa a proporção de preços da API: leitura de cache 0,1×, escrita 1,25× e saída 5× o preço da entrada. É uma aproximação, porque o peso exato no limite de uso não é público.

Se o prompt de algum agente mudar no `blueprint-sessions.js`, atualize os marcadores em `ROLES` no script.

### Commit com tudo o que a sessão mudou

Na F-21 (sessões 8 a 14, 2026-12-10), o implementador da sessão 10 alterou routers e casos de uso sem citá-los na lista de arquivos. O commit fez `git add` só da lista e rodou as checagens na árvore de trabalho inteira, então os testes passaram, mas os commits das sessões 10 e 11 ficaram quebrados. Desde então:
- cada sessão começa com a árvore limpa (o implementador para se não estiver);
- o commit adiciona tudo o que aparece no `git status` (menos CLAUDE.md, AGENTS.md e `.claude/`, que bloqueiam) e confere que nada ficou fora do stage antes das checagens, que assim testam exatamente o que vai no commit;
- os arquivos commitados fora da lista do implementador aparecem em `unlisted_files` no resultado.

### Outras lições da F-21

- **Migração local:** quando a sessão cria arquivo em `migrations/versions/`, o resultado traz a checagem manual "rodar `just migrate`". Na F-21, a sessão 8 criou a 0009 sem pedir isso, e o detalhe dos termos quebrou no banco local até a migração ser aplicada.
- **Versão do script:** o Claude Code carrega o workflow quando a sessão começa. Depois de mudar `blueprint-sessions.js`, abra uma sessão nova (ou rode com `scriptPath`) para que a mudança valha na próxima execução.

### Mudanças em discussão (não implementadas)

Levantadas em 2026-12-28, para decidir depois da correção da instabilidade do app.

**1. Corrigir médios e baixos por padrão.** Hoje os baixos sempre sobram, e os médios também sem `--fix-medium`.
- Todos os achados iriam para o corretor, e o `--fix-medium` deixaria de existir.
- A conferência cobriria de médio para cima. Um baixo não resolvido iria para o relatório, sem parar a execução.
- Custo medido em três execuções recentes: corrigir e revisar de novo somam cerca de 220 mil tokens ponderados por sessão, uns 23% de uma sessão média (~950 mil).

**2. QA visual nas sessões que mudam telas.** Hoje a comparação com o mockup é toda manual.
- Um agente abriria o app com dados de teste, tiraria prints em 360 px e no desktop e compararia com o mockup aprovado. As diferenças iriam para o corretor.
- Pré-requisito: exportar os mockups aprovados como imagem para o repositório (hoje ficam só no canvas) e dizer no blueprint qual quadro vale para cada tela.
- Custo estimado, não medido: 25% a 35% a mais por sessão com tela.
- Continuam manuais: animação, som, teclado e PWA no Android.
