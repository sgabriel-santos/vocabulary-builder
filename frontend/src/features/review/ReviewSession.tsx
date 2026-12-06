import { Undo2Icon } from "lucide-react";

import { Button } from "@/components/ui/button";

import { CardBack } from "./CardBack";
import { CardFront } from "./CardFront";
import { CardMenu } from "./CardMenu";
import { GradeButtons } from "./GradeButtons";
import { GradeHelp } from "./GradeHelp";
import { SAVE_ERROR_MESSAGE } from "./labels";
import { SessionSummary } from "./SessionSummary";
import { useReviewHotkeys } from "./useReviewHotkeys";
import { useReviewSession } from "./useReviewSession";

export function ReviewSession({ extend }: { extend: boolean }) {
  const {
    session,
    card,
    revealed,
    reveal,
    submit,
    submitting,
    saveFailed,
    canUndo,
    undo,
    suspend,
  } = useReviewSession(extend);

  useReviewHotkeys({ revealed, onReveal: reveal, onGrade: submit });

  if (session.isPending) {
    return <p className="text-muted-foreground">Carregando…</p>;
  }
  if (session.isError) {
    return (
      <div role="alert" className="space-y-2">
        <p className="text-destructive">Não foi possível carregar a revisão.</p>
        <Button
          variant="outline"
          size="sm"
          onClick={() => {
            void session.refetch();
          }}
        >
          Tentar novamente
        </Button>
      </div>
    );
  }

  const undoButton = canUndo && (
    <Button variant="ghost" size="sm" disabled={submitting} onClick={undo}>
      <Undo2Icon />
      Desfazer
    </Button>
  );

  if (!card) {
    return (
      <section className="space-y-4">
        {undoButton}
        <SessionSummary summary={session.data.summary} />
      </section>
    );
  }

  return (
    <section className="space-y-6">
      <div className="flex min-h-9 items-center justify-between gap-2">
        <div>{undoButton}</div>
        <CardMenu disabled={submitting} onSuspend={suspend} />
      </div>
      {revealed ? (
        <>
          <CardFront card={card} />
          <CardBack card={card} busy={submitting} onSuspend={suspend} />
          {saveFailed && (
            <p role="alert" className="text-destructive text-sm">
              {SAVE_ERROR_MESSAGE}
            </p>
          )}
          <GradeButtons intervals={card.intervals} disabled={submitting} onGrade={submit} />
        </>
      ) : (
        <CardFront card={card} onReveal={reveal} />
      )}
      <GradeHelp />
    </section>
  );
}
