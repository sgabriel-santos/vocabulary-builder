import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";

import { ErrorState } from "@/components/feedback/ErrorState";
import { CardSkeleton } from "@/components/feedback/skeletons";
import { PageHeader } from "@/components/layout/PageHeader";
import { progressQueryOptions } from "@/features/progress/queries";
import { streakText } from "@/features/progress/streak-text";

export const Route = createFileRoute("/_authenticated/streak")({
  component: StreakPage,
});

/** Provisória: o calendário entra na T-019. */
function StreakPage() {
  const progress = useQuery(progressQueryOptions());

  let body;
  if (progress.isPending) {
    body = <CardSkeleton />;
  } else if (progress.isError) {
    body = (
      <ErrorState
        what="seu progresso"
        onRetry={() => {
          void progress.refetch();
        }}
      />
    );
  } else {
    const { title, support } = streakText(progress.data);
    body = (
      <div>
        <p className="font-heading text-xl font-bold">{title}</p>
        <p className="text-muted-foreground">{support}</p>
      </div>
    );
  }

  return (
    <section className="space-y-6">
      <PageHeader title="Ofensiva" backTo="/" />
      {body}
    </section>
  );
}
