import { createFileRoute, Link } from "@tanstack/react-router";

import { buttonVariants } from "@/components/ui/button";

export const Route = createFileRoute("/_authenticated/practice/history")({
  component: PracticeHistoryPage,
});

function PracticeHistoryPage() {
  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">Histórico</h1>
      <Link to="/practice" className={buttonVariants({ variant: "outline" })}>
        Voltar para a prática
      </Link>
    </section>
  );
}
