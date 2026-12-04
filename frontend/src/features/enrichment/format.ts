const usdFormat = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "USD" });

/** A API manda valores em US$ como string decimal: "0.50" → "US$ 0,50". */
export function formatUsd(value: string): string {
  return usdFormat.format(Number(value)).replace(/\u00a0/g, " ");
}
