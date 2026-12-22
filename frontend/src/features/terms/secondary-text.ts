import type { components } from "@/api/schema";

export function secondaryText(item: components["schemas"]["TermListItemResponse"]): string | null {
  if (item.main_translation) return item.main_translation;
  if (item.status === "pending" || item.status === "enriching") return "Fica pronto em instantes";
  if (item.status === "failed") return "Não foi possível preparar";
  if (item.status === "unrecognized") return "Confira a grafia";
  return null;
}
