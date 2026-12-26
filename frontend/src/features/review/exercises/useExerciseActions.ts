import { useState } from "react";
import { toast } from "sonner";

import { $api, ApiError } from "@/api/client";
import { extractApiError } from "@/features/terms/error-messages";

import { DELETED_MESSAGE, EXERCISE_STALE_MESSAGE, STALE_MESSAGE } from "../labels";
import type { ExerciseReveal } from "../session-query";

export type RevealInput =
  | { kind: "choice"; choice_index: number }
  | { kind: "listening" }
  | { kind: "switch" }
  | { kind: "gap"; gap_sentence_id: string; parts: string[]; hint_used: boolean };

const HINT_RETRY_DELAY_MS = 1000;

/** Rede ou servidor: uma resposta 4xx não muda com nova tentativa. */
function isTransient(error: unknown): boolean {
  return !(error instanceof ApiError) || error.status >= 500;
}

type Action = "reveal" | "hint";

interface Target {
  cardId: string;
  version: number;
  cardKey: string;
}

/**
 * `reveal` do exercício (§4.2): sem efeito colateral no servidor. Cartão ou exercício
 * desatualizado e termo excluído recarregam a sessão; outro erro permite tentar de novo.
 */
export function useExerciseActions(refetch: () => void) {
  const mutation = $api.useMutation("post", "/api/v1/cards/{card_id}/exercise/reveal");
  const hintMutation = $api.useMutation("post", "/api/v1/cards/{card_id}/exercise/hint", {
    retry: (failureCount, error) => failureCount < 1 && isTransient(error),
    retryDelay: HINT_RETRY_DELAY_MS,
  });
  const [failed, setFailed] = useState<{ cardKey: string; action: Action } | null>(null);

  function handleError(target: Target, action: Action) {
    return (error: unknown) => {
      const code = extractApiError(error)?.code;
      if (code === "card_stale" || code === "exercise_stale" || code === "card_not_found") {
        toast(
          code === "card_stale"
            ? STALE_MESSAGE
            : code === "exercise_stale"
              ? EXERCISE_STALE_MESSAGE
              : DELETED_MESSAGE,
        );
        refetch();
      } else {
        setFailed({ cardKey: target.cardKey, action });
      }
    };
  }

  function reveal(target: Target, input: RevealInput, onSuccess: (data: ExerciseReveal) => void) {
    setFailed(null);
    mutation.mutate(
      { params: { path: { card_id: target.cardId } }, body: { ...input, version: target.version } },
      { onSuccess, onError: handleError(target, "reveal") },
    );
  }

  function hint(target: Target, gapSentenceId: string, onSuccess: (hints: string[]) => void) {
    setFailed(null);
    hintMutation.mutate(
      {
        params: { path: { card_id: target.cardId } },
        body: { version: target.version, gap_sentence_id: gapSentenceId },
      },
      {
        onSuccess: (data) => {
          onSuccess(data.hints);
        },
        onError: handleError(target, "hint"),
      },
    );
  }

  return { reveal, hint, pending: mutation.isPending || hintMutation.isPending, failed };
}
