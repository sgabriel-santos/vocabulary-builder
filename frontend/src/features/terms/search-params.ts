import type { SearchSchemaInput } from "@tanstack/react-router";

import type { operations } from "@/api/schema";

type SearchQuery = NonNullable<operations["terms-search"]["parameters"]["query"]>;

export type TermSort = NonNullable<SearchQuery["sort"]>;
export type TermStatusFilter = NonNullable<SearchQuery["status"]>;
export type MasteryFilter = NonNullable<SearchQuery["mastery"]>;

export const SORT_OPTIONS: readonly { value: TermSort; label: string }[] = [
  { value: "recent", label: "Mais recentes" },
  { value: "last_seen", label: "Visto por último" },
  { value: "alpha", label: "Alfabética" },
  { value: "occurrences", label: "Mais ocorrências" },
];

const STATUSES: readonly TermStatusFilter[] = [
  "all",
  "ready",
  "processing",
  "failed",
  "unrecognized",
  "merge_pending",
];

const MASTERIES: readonly MasteryFilter[] = [
  "all",
  "new",
  "learning",
  "review",
  "mastered",
  "leech",
  "suspended",
  "no_card",
];

export interface TermListSearch {
  q: string;
  sort: TermSort;
  status: TermStatusFilter;
  mastery: MasteryFilter;
  /** Termo aberto no painel lateral do desktop. */
  selected?: string;
}

function isSort(value: unknown): value is TermSort {
  return SORT_OPTIONS.some((option) => option.value === value);
}

function isStatus(value: unknown): value is TermStatusFilter {
  return STATUSES.some((status) => status === value);
}

function isMastery(value: unknown): value is MasteryFilter {
  return MASTERIES.some((mastery) => mastery === value);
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
    mastery: isMastery(search.mastery) ? search.mastery : "all",
    ...(typeof search.selected === "string" && { selected: search.selected }),
  };
}
