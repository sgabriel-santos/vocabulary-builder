import type { components } from "@/api/schema";
import type { AiBlock } from "@/features/ai-usage/limit-messages";

/** Quando o termo na fila fica pronto; com a IA bloqueada, não é "em instantes". */
export function readyText(block: AiBlock | null | undefined): string {
  if (block === "daily_limit") return "Fica pronto a partir de amanhã";
  if (block === "paused") return "Fica pronto quando a IA voltar";
  return "Fica pronto em instantes";
}

export function secondaryText(
  item: components["schemas"]["TermListItemResponse"],
  block: AiBlock | null | undefined,
): string | null {
  if (item.main_translation) return item.main_translation;
  if (item.status === "pending") return readyText(block);
  // Já está sendo processado: o bloqueio só segura a fila.
  if (item.status === "enriching") return readyText(null);
  if (item.status === "failed") return "Não foi possível preparar";
  if (item.status === "unrecognized") return "Confira a grafia";
  return null;
}
