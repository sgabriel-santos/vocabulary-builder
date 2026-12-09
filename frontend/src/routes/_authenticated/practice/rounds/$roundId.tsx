import { createFileRoute, Link } from "@tanstack/react-router";

import { buttonVariants } from "@/components/ui/button";

export const Route = createFileRoute("/_authenticated/practice/rounds/$roundId")({
  component: RoundDetailPage,
});

function RoundDetailPage() {
  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">Rodada</h1>
      <Link to="/practice/history" className={buttonVariants({ variant: "outline" })}>
        Voltar para o histórico
      </Link>
    </section>
  );
}
