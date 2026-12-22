import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import type { components } from "@/api/schema";
import { errorMessage } from "@/features/terms/error-messages";
import { invalidateTerms, termDetailKey } from "@/features/terms/useTermMutations";

import { SESSION_KEY } from "./session-query";
import { useSuspendCard } from "./useCardMutations";

type CardReview = components["schemas"]["CardReviewResponse"];
type TermDetail = components["schemas"]["TermDetailResponse"];

/** Suspender/reativar pelo detalhe do termo (RF-003). */
export function useSuspendTerm(termId: string) {
  const queryClient = useQueryClient();
  const mutation = useSuspendCard();

  function toggle(review: CardReview) {
    const suspended = !review.suspended;
    mutation.mutate(
      { params: { path: { card_id: review.card_id } }, body: { suspended } },
      {
        onSuccess: (saved) => {
          queryClient.setQueryData<TermDetail>(termDetailKey(termId), (current) =>
            current ? { ...current, review: saved } : current,
          );
          toast.success(suspended ? "Cartão suspenso." : "Cartão reativado.");
          void invalidateTerms(queryClient);
          void queryClient.invalidateQueries({ queryKey: SESSION_KEY });
        },
        onError: (error) => {
          toast.error(errorMessage(error));
        },
      },
    );
  }

  return { toggle, pending: mutation.isPending };
}
