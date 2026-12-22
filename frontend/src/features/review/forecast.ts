import type { components } from "@/api/schema";

export function cards(count: number): string {
  return `${String(count)} ${count === 1 ? "cartão" : "cartões"}`;
}

export function tomorrowCards(summary: components["schemas"]["SessionSummarySchema"]): number {
  return summary.tomorrow_reviews + summary.tomorrow_new;
}
