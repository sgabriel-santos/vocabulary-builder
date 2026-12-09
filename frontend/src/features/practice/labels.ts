import type { components } from "@/api/schema";

type TermVerdict = components["schemas"]["TermVerdict"];
type Naturalness = components["schemas"]["Naturalness"];

export const VERDICT_MARKS: Record<TermVerdict, string> = {
  good: "✅",
  awkward: "⚠️",
  wrong: "❌",
};

/** Rótulos acessíveis das marcas. */
export const VERDICT_LABELS: Record<TermVerdict, string> = {
  good: "Bem usado",
  awkward: "Uso estranho",
  wrong: "Errado ou ausente",
};

export const NATURALNESS_LABELS: Record<Naturalness, string> = {
  natural: "Natural",
  awkward: "Compreensível, mas estranho",
  forced: "Forçado",
};
