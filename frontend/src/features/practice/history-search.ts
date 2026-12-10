import type { SearchSchemaInput } from "@tanstack/react-router";

export interface HistorySearch {
  page: number;
}

/** `?page` inteiro ≥ 1; ausente ou inválido (URL editada à mão) → 1. */
export function validateHistorySearch(
  search: Record<string, unknown> & SearchSchemaInput,
): HistorySearch {
  const page = typeof search.page === "string" ? Number(search.page) : search.page;
  return { page: typeof page === "number" && Number.isSafeInteger(page) && page >= 1 ? page : 1 };
}
