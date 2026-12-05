const usdFormat = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "USD" });

/** A API manda valores em US$ como string decimal: "0.50" → "US$ 0,50". */
export function formatUsd(value: string): string {
  return usdFormat.format(Number(value)).replace(/\u00a0/g, " ");
}

const preciseUsdFormat = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
});

/** Para gasto e custo médio: com 2 casas, ~US$ 0,0016 por termo apareceria como "US$ 0,00". */
export function formatUsdPrecise(value: string): string {
  return preciseUsdFormat.format(Number(value)).replace(/\u00a0/g, " ");
}
