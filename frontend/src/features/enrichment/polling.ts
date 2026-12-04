import type { components } from "@/api/schema";

type TermStatus = components["schemas"]["TermStatus"];

/** Intervalo da atualização automática enquanto há termo na fila (RF-016). */
export const POLL_INTERVAL_MS = 3000;

export function isProcessing(status: TermStatus): boolean {
  return status === "pending" || status === "enriching";
}
