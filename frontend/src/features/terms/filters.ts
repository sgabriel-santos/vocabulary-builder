import type { components } from "@/api/schema";

import type { MasteryFilter, TermStatusFilter } from "./search-params";

export type Counts = components["schemas"]["TermCountsResponse"];

export interface Filter {
  status: TermStatusFilter;
  mastery: MasteryFilter;
}

interface Chip extends Filter {
  label: string;
  count: keyof Counts;
  /** Só aparece quando há termos na situação (RF-015). */
  conditional?: boolean;
}

const byMastery = (mastery: MasteryFilter) => ({ status: "all" as const, mastery });
const byStatus = (status: TermStatusFilter) => ({ status, mastery: "all" as const });

export const CHIPS: readonly Chip[] = [
  { label: "Todos", count: "total", ...byMastery("all") },
  { label: "Novos", count: "new", ...byMastery("new") },
  { label: "Aprendendo", count: "learning", ...byMastery("learning") },
  { label: "Em revisão", count: "review", ...byMastery("review") },
  { label: "Dominados", count: "mastered", ...byMastery("mastered") },
  { label: "Problemáticos", count: "leech", ...byMastery("leech") },
  { label: "Em preparo", count: "processing", conditional: true, ...byStatus("processing") },
  { label: "Falhou", count: "failed", conditional: true, ...byStatus("failed") },
  {
    label: "Não reconhecido",
    count: "unrecognized",
    conditional: true,
    ...byStatus("unrecognized"),
  },
  { label: "Suspensos", count: "suspended", conditional: true, ...byMastery("suspended") },
  {
    label: "Fusão pendente",
    count: "merge_pending",
    conditional: true,
    ...byStatus("merge_pending"),
  },
];

export const matches = (chip: Filter, filter: Filter) =>
  chip.status === filter.status && chip.mastery === filter.mastery;

/** Falso para os filtros sem botão (URL antiga com `ready` ou `no_card`). */
export function hasChip(filter: Filter): boolean {
  return CHIPS.some((chip) => matches(chip, filter));
}
