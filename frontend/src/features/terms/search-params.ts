import type { SearchSchemaInput } from "@tanstack/react-router";

import type { operations } from "@/api/schema";

type SearchQuery = NonNullable<operations["terms-search"]["parameters"]["query"]>;

export type TermSort = NonNullable<SearchQuery["sort"]>;
export type TermStatusFilter = NonNullable<SearchQuery["status"]>;

export const SORT_OPTIONS: readonly { value: TermSort; label: string }[] = [
  { value: "recent", label: "Mais recentes" },
  { value: "last_seen", label: "Visto por último" },
  { value: "alpha", label: "Alfabética" },
  { value: "occurrences", label: "Mais ocorrências" },
];

export const STATUS_OPTIONS: readonly { value: TermStatusFilter; label: string }[] = [
  { value: "all", label: "Todos" },
  { value: "ready", label: "Prontos" },
  { value: "processing", label: "Processando" },
  { value: "failed", label: "Falhou" },
  { value: "unrecognized", label: "Não reconhecido" },
  { value: "merge_pending", label: "Fusão pendente" },
];

export interface TermListSearch {
  q: string;
  sort: TermSort;
  status: TermStatusFilter;
}

function isSort(value: unknown): value is TermSort {
  return SORT_OPTIONS.some((option) => option.value === value);
}

function isStatus(value: unknown): value is TermStatusFilter {
  return STATUS_OPTIONS.some((option) => option.value === value);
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
    status: isStatus(search.status) ? search.status : "all",
  };
}
