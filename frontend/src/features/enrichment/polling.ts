import type { components } from "@/api/schema";

type TermStatus = components["schemas"]["TermStatus"];

/** Intervalo da atualização automática enquanto há termo na fila (RF-016). */
export const POLL_INTERVAL_MS = 3000;

/**
 * Áudio na fila parado (limite diário, trava mensal, backlog): sem mudança nos áudios "gerando"
 * por este tempo, o detalhe deixa de se atualizar sozinho.
 */
export const AUDIO_POLL_MAX_MS = 2 * 60 * 1000;

export function isProcessing(status: TermStatus): boolean {
  return status === "pending" || status === "enriching";
}
