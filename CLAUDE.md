# CLAUDE.md

Instruções para agentes de IA que trabalham neste repositório.

## Contexto do projeto

As instruções canônicas para agentes (stack, estrutura, convenções, o que fazer e não fazer, decisões arquiteturais) estão no `AGENTS.md`:

@AGENTS.md

- Visão, escopo, modelo de domínio e roadmap: [`docs/project-overview.md`](docs/project-overview.md)
- Plano de entregas: [`docs/delivery-plan.md`](docs/delivery-plan.md)
- Especificação do scaffolding: [`docs/scaffolding-specification.md`](docs/scaffolding-specification.md)
- Decisões arquiteturais: [`docs/adr/`](docs/adr/README.md)

## Commits

### Fluxo de aprovação

1. Antes de qualquer commit, apresente ao usuário:
   - os arquivos que serão incluídos (`git add ...`);
   - a mensagem completa do commit (título e corpo).
2. **Aguarde a aprovação explícita do usuário.** Não faça commit sem ela.
3. Só depois da aprovação, execute o commit exatamente como foi aprovado. Se o usuário pedir ajustes, apresente a nova versão e aguarde outra aprovação.

Uma aprovação vale apenas para o commit apresentado. Não vale para commits seguintes.

### Execução autônoma de sessões (exceção opt-in)

Só vale quando o próprio usuário inicia o workflow `blueprint-sessions` (`.claude/workflows/blueprint-sessions.js`) indicando as sessões: `/blueprint-sessions docs/<feature>/blueprint-<feature>.md 6 7 [--fix-medium]`. Ao iniciá-lo, ele aprova de antemão o commit de cada sessão indicada. Fora disso, vale o fluxo de aprovação acima.

O modo automático de permissões barra o `git commit` dos subagentes; a máquina precisa de `Bash(git commit:*)` em `.claude/settings.local.json` (local, fora do git).

- Commit só na branch `feat/*` em que o workflow foi iniciado, um por sessão, no formato desta seção e só com os arquivos da sessão.
- Nunca `push`, PR, merge, rebase nem commit na `main`; o PR continua sendo o ponto de revisão do usuário.
- O agente **para e devolve o motivo** em vez de decidir sozinho quando:
  - o blueprint é ambíguo ou contraditório, ou a tarefa depende de algo ainda não implementado;
  - a solução exige desviar de escopo, arquitetura, modelo de dados ou ADR, ou esbarra numa questão em aberto (overview §15);
  - `lint`, `typecheck`, testes ou `gen-client` continuam falhando depois de tentativas razoáveis;
  - há erro de ambiente (rede, proxy TLS, Docker, credenciais);
  - a revisão independente aponta um problema crítico ou alto (ou médio, com `--fix-medium`) que a correção não resolve.
- Desvio pequeno e local (nome, organização interna, um caso de teste a mais) pode seguir, desde que registrado no corpo do commit e numa nota no blueprint, como já é feito nas sessões manuais.

### Formato da mensagem

- **Idioma:** inglês.
- **Padrão:** [Conventional Commits](https://www.conventionalcommits.org/): `<type>(<scope opcional>): <descrição>`.
  - Tipos usuais: `feat`, `fix`, `docs`, `chore`, `refactor`, `test`, `style`, `perf`, `build`, `ci`.
- **Título:** no imperativo, em minúsculas após o tipo, sem ponto final, com até ~72 caracteres.
- **Corpo (opcional):** uma linha em branco depois do título, seguida de tópicos (`- ...`) explicando o que mudou e por quê.
- Referencie funcionalidades pelos códigos `F-xx` quando aplicável (ex.: `feat(review): add FSRS scheduling (F-05)`).

### Sem atribuição de autoria da IA

A mensagem de commit deve ser **limpa**. Não inclua:

- linhas `Co-Authored-By:` referentes a agentes de IA;
- rodapés como "Generated with ..." ou menções à ferramenta de IA.

O mesmo vale para o título e a descrição de pull requests: sem rodapé "Generated with ..." nem atribuição à IA (o squash merge usa esse texto).

Exemplo de mensagem esperada:

```
chore: initial project setup with docs and Claude Code skills

- Add project overview (vision, scope, domain model, roadmap)
- Add delivery plan for Phase 0 and Phase 1 (MVP)
- Add Claude Code skills for the scaffolding and feature pipelines
```
