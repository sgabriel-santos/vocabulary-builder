import { createFileRoute } from "@tanstack/react-router";

import { RoundDetail } from "@/features/practice/RoundDetail";

export const Route = createFileRoute("/_authenticated/practice/rounds/$roundId")({
  component: RoundDetailPage,
});

function RoundDetailPage() {
  const { roundId } = Route.useParams();
  return <RoundDetail key={roundId} roundId={roundId} />;
}
