import { ChevronRightIcon } from "lucide-react";

import type { components } from "@/api/schema";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";

import { formatDue } from "./format-due";
import { MASTERY_LABELS, SUSPENDED_LABEL } from "./labels";
import { StrengthBars } from "./StrengthBars";

type CardReview = components["schemas"]["CardReviewResponse"];

function dueText({ suspended, due_in_days }: CardReview): string {
  if (suspended) return "";
  const due = formatDue(due_in_days, false);
  if (due_in_days === null || due_in_days < 0) return ` · ${due}`;
  return ` · próxima ${due}`;
}

/** Faixa da revisão no detalhe (RF-017); o toque mostra os lapsos. */
export function ReviewBlock({ review }: { review: CardReview }) {
  return (
    <section>
      <h2 className="sr-only">Revisão</h2>
      <Collapsible className="bg-card rounded-[0.875rem] border">
        <CollapsibleTrigger className="group focus-visible:ring-ring/50 flex min-h-11 w-full items-center gap-2.5 rounded-[0.875rem] px-3.5 py-3 text-left outline-none focus-visible:ring-3">
          <StrengthBars strength={review.strength} />
          <span className="flex-1 text-sm">
            <b>{review.suspended ? SUSPENDED_LABEL : MASTERY_LABELS[review.mastery]}</b>
            <span className="text-muted-foreground">{dueText(review)}</span>
          </span>
          <ChevronRightIcon
            aria-hidden="true"
            className="text-muted-foreground size-4.5 transition-transform group-data-panel-open:rotate-90"
          />
        </CollapsibleTrigger>
        <CollapsibleContent className="px-3.5 pb-3 text-sm">
          <dl className="flex gap-2">
            <dt className="text-muted-foreground">Lapsos</dt>
            <dd>{review.lapses}</dd>
          </dl>
        </CollapsibleContent>
      </Collapsible>
    </section>
  );
}
