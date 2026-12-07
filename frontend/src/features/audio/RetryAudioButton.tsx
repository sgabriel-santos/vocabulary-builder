import { toast } from "sonner";

import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { formatUsd } from "@/features/enrichment/format";
import { errorMessage, extractApiError } from "@/features/terms/error-messages";
import { useRefreshTerm } from "@/features/terms/useTermMutations";

import { useRetryAudio } from "./useRetryAudio";

type AudioRef = components["schemas"]["AudioRefOut"];

// O estado mudou desde a carga (já voltou à fila ou o texto deixou de existir).
const STALE_CODES = new Set(["audio_not_failed", "audio_not_found"]);

// A mensagem geral do limite fala do enriquecimento; aqui o pedido recusado é o do áudio.
function retryErrorMessage(error: unknown): string {
  const info = extractApiError(error);
  if (info?.code === "daily_limit_reached") {
    return `Limite diário de IA atingido (${formatUsd(info.limit ?? "0")}). Tente amanhã ou aumente o limite nas configurações.`;
  }
  return errorMessage(error);
}

/** "Gerar áudio de novo" junto do botão de um áudio que falhou de vez (RF-004). */
export function RetryAudioButton({ termId, audio }: { termId: string; audio: AudioRef | null }) {
  const retry = useRetryAudio(termId);
  const refresh = useRefreshTerm(termId);

  if (audio?.status !== "failed" || audio.clip_id === null) return null;
  const clipId = audio.clip_id;

  return (
    <Button
      type="button"
      size="xs"
      variant="outline"
      disabled={retry.isPending}
      onClick={() => {
        retry.mutate(
          { params: { path: { clip_id: clipId } } },
          {
            onError: (error) => {
              toast.error(retryErrorMessage(error));
              const code = extractApiError(error)?.code;
              if (code !== undefined && STALE_CODES.has(code)) void refresh();
            },
          },
        );
      }}
    >
      Gerar áudio de novo
    </Button>
  );
}
