export const TERM_COUNTS = [2, 3, 4] as const;
export type TermCount = (typeof TERM_COUNTS)[number];

export const DEFAULT_TERM_COUNT: TermCount = 3;

const STORAGE_KEY = "vocab.practice.termCount";

function isTermCount(value: number): value is TermCount {
  return (TERM_COUNTS as readonly number[]).includes(value);
}

/** Última quantidade escolhida neste aparelho (RF-002); qualquer valor estranho vira o padrão. */
export function loadTermCount(): TermCount {
  try {
    const stored = Number(window.localStorage.getItem(STORAGE_KEY));
    return isTermCount(stored) ? stored : DEFAULT_TERM_COUNT;
  } catch {
    // Armazenamento bloqueado (navegação privada, política do navegador).
    return DEFAULT_TERM_COUNT;
  }
}

export function saveTermCount(count: TermCount): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, String(count));
  } catch {
    // Sem armazenamento a escolha vale só até sair da tela.
  }
}
