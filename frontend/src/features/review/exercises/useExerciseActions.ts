import { useState } from "react";
import { toast } from "sonner";

import { $api, isTransient } from "@/api/client";
import { extractApiError } from "@/features/terms/error-messages";

import { DELETED_MESSAGE, EXERCISE_STALE_MESSAGE, STALE_MESSAGE } from "../labels";
import type { ExerciseReveal } from "../session-query";

export type RevealInput =
  | { kind: "choice"; choice_index: number }
  | { kind: "listening" }
  | { kind: "switch" }
  | { kind: "gap"; gap_sentence_id: string; parts: string[]; hint_used: boolean };

// As duas rotas não têm efeito no servidor: repetir é seguro.
const RETRY_ONCE = {
  retry: (failureCount: number, error: unknown) => failureCount < 1 && isTransient(error),
  retryDelay: 1000,
};

export type FailedAction = RevealInput | { kind: "hint" };

export interface ActionFailure {
  action: FailedAction;
  /** Sem internet no momento da falha. */
  offline: boolean;
}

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
  const mutation = $api.useMutation("post", "/api/v1/cards/{card_id}/exercise/reveal", RETRY_ONCE);
  const hintMutation = $api.useMutation(
    "post",
    "/api/v1/cards/{card_id}/exercise/hint",
    RETRY_ONCE,
  );
  const [failed, setFailed] = useState<(ActionFailure & { cardKey: string }) | null>(null);

  function handleError(target: Target, action: FailedAction) {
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
        setFailed({ cardKey: target.cardKey, action, offline: !navigator.onLine });
      }
    };
  }

  function reveal(target: Target, input: RevealInput, onSuccess: (data: ExerciseReveal) => void) {
    setFailed(null);
    mutation.mutate(
      { params: { path: { card_id: target.cardId } }, body: { ...input, version: target.version } },
      { onSuccess, onError: handleError(target, input) },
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
        onError: handleError(target, { kind: "hint" }),
      },
    );
  }

  return { reveal, hint, pending: mutation.isPending || hintMutation.isPending, failed };
}
