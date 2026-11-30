import type { SearchSchemaInput } from "@tanstack/react-router";

import type { operations } from "@/api/schema";

export type TermSort = NonNullable<
  NonNullable<operations["terms-search"]["parameters"]["query"]>["sort"]
>;

export const SORT_OPTIONS: readonly { value: TermSort; label: string }[] = [
  { value: "recent", label: "Mais recentes" },
  { value: "last_seen", label: "Visto por último" },
  { value: "alpha", label: "Alfabética" },
  { value: "occurrences", label: "Mais ocorrências" },
];

export interface TermListSearch {
  q: string;
  sort: TermSort;
}

function isSort(value: unknown): value is TermSort {
  return SORT_OPTIONS.some((option) => option.value === value);
}

/**
 * Valores ausentes ou desconhecidos caem no default (URL editada à mão não quebra a tela).
 * `SearchSchemaInput` deixa os params opcionais para quem navega até a lista.
 */
export function validateTermListSearch(
  search: Record<string, unknown> & SearchSchemaInput,
): TermListSearch {
  return {
    q: typeof search.q === "string" ? search.q : "",
    sort: isSort(search.sort) ? search.sort : "recent",
  };
}
