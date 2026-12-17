import { useState } from "react";
import { toast } from "sonner";

import { $api } from "@/api/client";
import { extractApiError } from "@/features/terms/error-messages";

import { DELETED_MESSAGE, EXERCISE_STALE_MESSAGE, STALE_MESSAGE } from "../labels";
import type { ExerciseReveal } from "../session-query";

export type RevealInput =
  { kind: "choice"; choice_index: number } | { kind: "listening" } | { kind: "switch" };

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
  const [failedKey, setFailedKey] = useState<string | null>(null);

  function reveal(target: Target, input: RevealInput, onSuccess: (data: ExerciseReveal) => void) {
    setFailedKey(null);
    mutation.mutate(
      { params: { path: { card_id: target.cardId } }, body: { ...input, version: target.version } },
      {
        onSuccess,
        onError: (error) => {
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
            setFailedKey(target.cardKey);
          }
        },
      },
    );
  }

  return { reveal, pending: mutation.isPending, failedKey };
}
