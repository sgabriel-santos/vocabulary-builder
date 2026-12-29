import type { CSSProperties } from "react";
import { toast } from "sonner";

import { errorMessage, extractApiError } from "@/features/terms/error-messages";

import { LIMIT_DESCRIPTIONS, LIMIT_TITLES, limitBlock } from "./limit-messages";

const WARNING_STYLE = {
  "--normal-bg": "var(--warning-soft)",
  "--normal-border": "var(--warning-soft)",
  "--normal-text": "var(--foreground)",
} as CSSProperties;

/** Toast de um pedido de IA que falhou: o limite é um aviso, o resto é erro. */
export function toastRequestError(error: unknown): void {
  const block = limitBlock(extractApiError(error)?.code);
  if (!block) {
    toast.error(errorMessage(error));
    return;
  }
  toast.warning(LIMIT_TITLES[block], {
    description: LIMIT_DESCRIPTIONS.retry[block],
    style: WARNING_STYLE,
    classNames: { icon: "text-warning-text", title: "!font-bold", description: "!text-foreground" },
  });
}
