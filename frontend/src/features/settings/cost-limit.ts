const LIMIT_PATTERN = /^\d+(?:[.,]\d{1,2})?$/;
const LIMIT_MAX = 10;

/** "0,5" ou "0.50" → "0.50"; `undefined` fora do formato ou da faixa de 0 a 10 (FRD §5.4). */
export function parseCostLimit(input: string): string | undefined {
  const value = input.trim();
  if (!LIMIT_PATTERN.test(value)) return undefined;
  const amount = Number(value.replace(",", "."));
  if (amount > LIMIT_MAX) return undefined;
  return amount.toFixed(2);
}

/** "0.50" → "0,50", para o campo editável. */
export function costLimitInput(value: string): string {
  return Number(value).toFixed(2).replace(".", ",");
}
