export const meta = {
  name: 'blueprint-sessions',
  description: 'Implementa sessões de um blueprint em sequência: implementar, revisar, corrigir, verificar e commitar, parando na primeira escalada',
  whenToUse: 'Rodar sessões do blueprint de forma autônoma. Uso: /blueprint-sessions docs/<feature>/blueprint-<feature>.md 5 6 [--fix-medium] [--opus]. args também aceita { blueprint, sessions: [5, 6], fixMedium: true, opus: true }',
  phases: [
    { title: 'Implementar', detail: 'um agente novo por sessão, skill feature-development em modo autônomo (Sonnet; Opus com --opus)', model: 'sonnet' },
    { title: 'Revisar', detail: 'agente independente compara o diff com blueprint e FRD; a revisão de novo só confere os achados corrigidos', model: 'opus' },
    { title: 'Corrigir', detail: 'quando a revisão aponta crítico ou alto (e médio, com --fix-medium)', model: 'sonnet' },
    { title: 'Commitar', detail: 'barreiras de qualidade e commit da sessão', model: 'haiku' },
  ],
}

const IMPL = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['ok', 'blocked'] },
    reason: { type: 'string', description: 'Motivo do bloqueio; vazio se ok' },
    tasks: { type: 'array', items: { type: 'string' } },
    files: { type: 'array', items: { type: 'string' }, description: 'Arquivos criados ou alterados nesta sessão' },
    deviations: { type: 'array', items: { type: 'string' }, description: 'Desvios do blueprint, cada um já registrado em nota no blueprint' },
    manual_checks: { type: 'array', items: { type: 'string' }, description: 'Conferências manuais do blueprint que ficaram para o usuário' },
    summary: { type: 'string' },
  },
  required: ['status', 'reason', 'tasks', 'files', 'deviations', 'manual_checks', 'summary'],
}

const REVIEW = {
  type: 'object',
  properties: {
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          severity: { type: 'string', enum: ['critical', 'high', 'medium', 'low'] },
          file: { type: 'string' },
          description: { type: 'string' },
        },
        required: ['severity', 'file', 'description'],
      },
    },
  },
  required: ['findings'],
}

const COMMIT = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['committed', 'blocked'] },
    reason: { type: 'string' },
    hash: { type: 'string' },
    message: { type: 'string' },
    unlisted_files: { type: 'array', items: { type: 'string' }, description: 'Arquivos commitados que não estavam na lista do implementador' },
  },
  required: ['status', 'reason', 'hash', 'message', 'unlisted_files'],
}

// Aceita o texto do comando ("docs/.../blueprint-x.md 6 7 --fix-medium --opus") ou o objeto { blueprint, sessions, fixMedium, opus }
let blueprint, sessions, fixMedium, opus
if (typeof args === 'string') {
  const parts = args.trim().split(/[\s,]+/)
  blueprint = parts.find((p) => p.endsWith('.md'))
  sessions = parts.filter((p) => /^\d+$/.test(p)).map(Number)
  fixMedium = parts.includes('--fix-medium')
  opus = parts.includes('--opus')
} else {
  blueprint = args && args.blueprint
  sessions = (args && args.sessions) || []
  fixMedium = Boolean(args && args.fixMedium)
  opus = Boolean(args && args.opus)
}
if (!blueprint || !sessions.length) {
  throw new Error('Uso: /blueprint-sessions docs/<feature>/blueprint-<feature>.md 6 7 [--fix-medium] [--opus]')
}
const FIX = fixMedium ? ['critical', 'high', 'medium'] : ['critical', 'high']
// Na E5, toda em Opus, o implementador custou ~73% da execução (ver README); o Sonnet segue bem um blueprint detalhado
const IMPL_MODEL = opus ? 'opus' : 'sonnet'
log(`Sessões ${sessions.join(', ')}; implementador: ${IMPL_MODEL}; corrige achados: ${FIX.join(', ')}`)

// Cada agente recomeçava a ler o blueprint em pedaços às cegas; este roteiro limita a leitura ao necessário
const readingGuide = (n) =>
  `Leitura econômica (cada passo reenvia todo o contexto, então cada arquivo lido pesa em todos os passos seguintes):\n` +
  `- Do blueprint, leia só a linha da sessão ${n} na tabela "Sessões de desenvolvimento" e as seções que ela lista em "Leitura inicial", além das tarefas da sessão. ` +
  `Localize os cabeçalhos com \`grep -n '^#' ${blueprint}\` e leia cada seção uma vez só, com \`sed -n\` nos limites exatos. Não leia o blueprint inteiro.\n` +
  `- Do FRD, leia só os RF/RN/edge cases citados nas tarefas (\`grep -n\`).\n` +
  `- Não releia arquivo que já está no contexto. Não leia docs/project-overview.md nem docs/scaffolding-specification.md inteiros (só uma seção, se uma tarefa a citar).\n` +
  `- Saída de comandos enxuta: \`pytest -q\`, \`| tail\` nas suítes, saída longa redirecionada para arquivo no diretório de rascunho e lida com \`grep\`/\`tail\`.`

const serious = (r) => (r ? r.findings.filter((f) => FIX.includes(f.severity)) : [])
const fmt = (fs) => fs.map((f) => `- [${f.severity}] ${f.file}: ${f.description}`).join('\n')

const done = []

for (const n of sessions) {
  const previous = done.length
    ? `Sessões já feitas nesta execução (os desvios já estão no blueprint e nos commits):\n${done
        .map((d) => `- Sessão ${d.session} (${d.hash}): ${d.summary}${d.deviations.length ? ` Desvios: ${d.deviations.join('; ')}` : ''}`)
        .join('\n')}\n\n`
    : ''

  phase('Implementar')
  const impl = await agent(
    `${previous}Implemente a sessão ${n} do blueprint \`${blueprint}\` com a skill feature-development, em **modo autônomo** (seção "Modo autônomo" da skill e "Execução autônoma de sessões" do CLAUDE.md).\n\n` +
      `- Antes de tudo, rode \`git status --porcelain\`. Se houver qualquer arquivo modificado ou novo, devolva "blocked" com a lista: o commit da sessão anterior deixou algo de fora, ou há trabalho que não é desta sessão.\n` +
      `- Descubra as tarefas da sessão ${n} na tabela de sessões do blueprint e faça a leitura inicial indicada ali; o FRD fica na mesma pasta do blueprint.\n` +
      `- Use \`git log\` para ver o que as sessões anteriores entregaram.\n` +
      `- Rode \`just lint\`, \`just typecheck\` e os testes relevantes até ficarem verdes; rode \`just gen-client\` se mudar rotas ou schemas.\n` +
      `- Conferências manuais do encerramento da sessão que exigem o usuário (navegador, celular, ouvir áudio): não tente simular, liste em manual_checks.\n` +
      `- Não faça commit e não altere CLAUDE.md, AGENTS.md, .claude/ nem a memória.\n` +
      `- Em qualquer condição de parada do CLAUDE.md, devolva status "blocked" com o motivo, sem contornar.\n\n` +
      readingGuide(n),
    { label: `implementar:sessão-${n}`, phase: 'Implementar', schema: IMPL, model: IMPL_MODEL },
  )
  if (!impl || impl.status !== 'ok') {
    return { stopped_at: n, stage: 'implementar', reason: impl ? impl.reason : 'agente falhou', impl, done }
  }

  const reviewPrompt =
    `Revise, como revisor independente, a implementação **não commitada** da sessão ${n} (tarefas ${impl.tasks.join(', ')}) do blueprint \`${blueprint}\`, usando os critérios da skill feature-review (conformidade com blueprint e FRD, boas práticas, testes, segurança).\n\n` +
    `- O escopo é o diff atual (\`git status\` e \`git diff\`, incluindo arquivos novos) contra os critérios de aceite dessas tarefas; não revise sessões futuras.\n` +
    `- Não altere arquivos e não grave o relatório em docs/: devolva só os findings.\n` +
    `- critical/high: bug, requisito ou regra do FRD não atendido, teste que não prova o critério de aceite, falha de segurança. medium/low: o resto.\n` +
    `- Do blueprint, leia só as tarefas ${impl.tasks.join(', ')} e as seções que elas citam (\`grep -n '^#'\` para achar os limites); do FRD, só os RF/RN citados. Leia o diff por partes (\`git diff --stat\` primeiro) e não releia o que já está no contexto.`

  phase('Revisar')
  let review = await agent(reviewPrompt, { label: `revisar:sessão-${n}`, phase: 'Revisar', schema: REVIEW, model: 'opus' })

  if (serious(review).length) {
    phase('Corrigir')
    const fix = await agent(
      `A revisão independente da sessão ${n} do blueprint \`${blueprint}\` apontou problemas a corrigir no código ainda não commitado:\n\n${fmt(serious(review))}\n\n` +
        `Corrija cada um em modo autônomo (mesmas regras do CLAUDE.md), com teste que prove a correção, e rode \`just lint\`, \`just typecheck\` e os testes relevantes. ` +
        `Se um finding estiver errado, não o "corrija": explique em summary. Se a correção exigir decisão do usuário, devolva "blocked". Não faça commit. ` +
        `Leia só os arquivos e trechos que os findings apontam; consulte o blueprint e o FRD apenas no ponto necessário (\`grep -n\`).`,
      { label: `corrigir:sessão-${n}`, phase: 'Corrigir', schema: IMPL, model: 'sonnet' },
    )
    if (!fix || fix.status !== 'ok') {
      return { stopped_at: n, stage: 'corrigir', reason: fix ? fix.reason : 'agente falhou', findings: review.findings, done }
    }
    impl.files = [...new Set([...impl.files, ...fix.files])]
    impl.deviations.push(...fix.deviations)

    const minorBefore = review.findings.filter((f) => !FIX.includes(f.severity))
    const recheck = await agent(
      `Confira se cada problema abaixo, apontado pela revisão da sessão ${n} do blueprint \`${blueprint}\`, foi resolvido no código ainda não commitado ` +
        `(\`git diff\` dos arquivos citados; o corretor explicou assim: ${fix.summary}).\n\n${fmt(serious(review))}\n\n` +
        `- Devolva em findings só o que continua sem solução ou um problema crítico/alto que a própria correção introduziu (mesma severidade). Lista vazia se tudo foi resolvido.\n` +
        `- Se o corretor argumentou que um finding estava errado, julgue o argumento: aceito, o finding sai; rejeitado, ele continua.\n` +
        `- Não revise o resto da sessão, não altere arquivos.`,
      { label: `revisar-de-novo:sessão-${n}`, phase: 'Revisar', schema: REVIEW, model: 'sonnet' },
    )
    if (!recheck || serious(recheck).length) {
      return { stopped_at: n, stage: 'revisar', reason: 'problemas persistem após a correção', findings: recheck ? recheck.findings : review.findings, done }
    }
    review = { findings: minorBefore }
  }

  phase('Commitar')
  const commit = await agent(
    `Finalize a sessão ${n} (tarefas ${impl.tasks.join(', ')}) do blueprint \`${blueprint}\` com um commit, seguindo a seção "Execução autônoma de sessões" do CLAUDE.md.\n\n` +
      `1. Confirme que a branch atual é \`feat/*\`; se não for, devolva "blocked".\n` +
      `2. A sessão começou com a árvore limpa, então todo arquivo modificado ou novo no \`git status --porcelain\` é dela. Faça \`git add\` de todos. Se algum for CLAUDE.md, AGENTS.md ou estiver em .claude/, devolva "blocked" sem commitar. ` +
      `Lista do implementador: ${impl.files.join(', ') || '(vazia)'}. Devolva em unlisted_files os que você adicionou e não estão nela (o implementador esqueceu de citá-los; mesmo assim são da sessão). ` +
      `Depois do \`git add\`, \`git status --porcelain\` não pode mostrar nada fora do stage: assim as checagens abaixo testam exatamente o que vai no commit.\n` +
      `3. Rode \`just lint\`, \`just typecheck\` e \`just test\` (Docker precisa estar ativo). Rode \`just test\` **uma vez só**, com a saída inteira redirecionada para um arquivo no seu diretório de rascunho (fora do repositório), e leia o resumo e as falhas desse arquivo (\`tail\`, \`grep\`); não rode a suíte de novo só para ver a saída. Se a sessão mexeu em rotas ou schemas, rode \`just gen-client\` e confirme que nada mudou depois. Qualquer falha: devolva "blocked" com a saída relevante; não corrija nada aqui.\n` +
      `4. Mensagem em inglês, Conventional Commits, no estilo dos commits anteriores da branch (\`git log\`), com o código F-xx; corpo em tópicos com o que mudou e os desvios: ${impl.deviations.join('; ') || 'nenhum'}. Sem Co-Authored-By nem menção à IA.\n` +
      `5. Devolva o hash curto e a mensagem completa.\n\n` +
      `Não leia o blueprint, o FRD nem o código: o resumo da sessão basta para a mensagem (${impl.summary}).`,
    { label: `commitar:sessão-${n}`, phase: 'Commitar', schema: COMMIT, model: 'haiku', effort: 'low' },
  )
  if (!commit || commit.status !== 'committed') {
    return { stopped_at: n, stage: 'commitar', reason: commit ? commit.reason : 'agente falhou', done }
  }

  if (commit.unlisted_files.length) log(`Sessão ${n}: commitados também ${commit.unlisted_files.join(', ')}, fora da lista do implementador`)
  const minor = review.findings.filter((f) => !FIX.includes(f.severity))
  // Na F-21 a sessão 8 criou migração sem pedir `just migrate`, e o detalhe quebrou no banco local
  const migrated = [...impl.files, ...commit.unlisted_files].some((f) => f.includes('migrations/versions/'))
  if (migrated) impl.manual_checks.unshift(`Sessão ${n}: rodar \`just migrate\` no banco local (a sessão criou migração)`)
  done.push({ session: n, impl_model: IMPL_MODEL, hash: commit.hash, unlisted_files: commit.unlisted_files, message: commit.message, summary: impl.summary, deviations: impl.deviations, manual_checks: impl.manual_checks, minor_findings: minor })
  log(`Sessão ${n} commitada (${commit.hash})`)
}

return { completed: true, done }
