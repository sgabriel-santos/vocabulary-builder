import { createFileRoute } from "@tanstack/react-router";

import { TermDetail } from "@/features/terms/TermDetail";

export const Route = createFileRoute("/_authenticated/terms/$termId")({
  component: TermDetailPage,
});

function TermDetailPage() {
  const { termId } = Route.useParams();
  // `key`: o link de conflito leva a outro termo pela mesma rota; o estado de edição não deve vazar.
  return <TermDetail key={termId} termId={termId} />;
}
