import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { errorMessage } from "@/features/terms/error-messages";
import { LIST_KEY, termDetailKey } from "@/features/terms/useTermMutations";

import { formatDue } from "./format-due";
import { MasteryBadge } from "./MasteryBadge";
import { SESSION_KEY } from "./session-query";
import { StrengthBars } from "./StrengthBars";
import { useSuspendCard } from "./useCardMutations";

type CardReview = components["schemas"]["CardReviewResponse"];
type TermDetail = components["schemas"]["TermDetailResponse"];

/** Bloco "Revisão" do detalhe (RF-016) com suspender/reativar (RF-003). */
export function ReviewBlock({ termId, review }: { termId: string; review: CardReview }) {
  const queryClient = useQueryClient();
  const mutation = useSuspendCard();

  function toggle() {
    const suspended = !review.suspended;
    mutation.mutate(
      { params: { path: { card_id: review.card_id } }, body: { suspended } },
      {
        onSuccess: (saved) => {
          queryClient.setQueryData<TermDetail>(termDetailKey(termId), (current) =>
            current ? { ...current, review: saved } : current,
          );
          toast.success(suspended ? "Cartão suspenso." : "Cartão reativado.");
          void queryClient.invalidateQueries({ queryKey: LIST_KEY });
          void queryClient.invalidateQueries({ queryKey: SESSION_KEY });
        },
        onError: (error) => {
          toast.error(errorMessage(error));
        },
      },
    );
  }

  return (
    <section className="space-y-3 rounded-md border p-4">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold">Revisão</h2>
        <MasteryBadge mastery={review.mastery} suspended={review.suspended} />
        <StrengthBars strength={review.strength} />
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
        <dt className="text-muted-foreground">Próxima revisão</dt>
        <dd>{formatDue(review.due_in_days, review.suspended)}</dd>
        <dt className="text-muted-foreground">Lapsos</dt>
        <dd>{review.lapses}</dd>
      </dl>
      <Button variant="outline" size="sm" disabled={mutation.isPending} onClick={toggle}>
        {review.suspended ? "Reativar" : "Suspender"}
      </Button>
    </section>
  );
}
