import { Link } from "@tanstack/react-router";

import { Button, buttonVariants } from "@/components/ui/button";

import { CardBack } from "./CardBack";
import { CardFront } from "./CardFront";
import { GradeButtons } from "./GradeButtons";
import { GradeHelp } from "./GradeHelp";
import { SAVE_ERROR_MESSAGE } from "./labels";
import { useReviewHotkeys } from "./useReviewHotkeys";
import { useReviewSession } from "./useReviewSession";

export function ReviewSession({ extend }: { extend: boolean }) {
  const { session, card, revealed, reveal, submit, submitting, saveFailed } =
    useReviewSession(extend);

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

  if (!card) {
    return (
      <section className="space-y-4">
        <h1 className="text-2xl font-semibold">Sessão concluída</h1>
        <Link to="/" className={buttonVariants({ variant: "outline" })}>
          Voltar para Revisar
        </Link>
      </section>
    );
  }

  return (
    <section className="space-y-6">
      {revealed ? (
        <>
          <CardFront card={card} />
          <CardBack card={card} />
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
