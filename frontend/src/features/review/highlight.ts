export interface HighlightParts {
  before: string;
  match: string;
  after: string;
}

/**
 * O backend manda `[start, end)` em code points; `Array.from` percorre a frase do mesmo jeito,
 * então caracteres fora do BMP (emoji) antes do termo não deslocam a marcação.
 */
export function splitHighlight(
  text: string,
  range: readonly number[] | null,
): HighlightParts | null {
  if (range?.length !== 2) return null;
  const chars = Array.from(text);
  const [start = -1, end = -1] = range;
  if (!Number.isInteger(start) || !Number.isInteger(end)) return null;
  if (start < 0 || end <= start || end > chars.length) return null;
  return {
    before: chars.slice(0, start).join(""),
    match: chars.slice(start, end).join(""),
    after: chars.slice(end).join(""),
  };
}
