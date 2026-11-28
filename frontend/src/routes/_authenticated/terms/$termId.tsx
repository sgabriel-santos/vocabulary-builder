import { createFileRoute } from "@tanstack/react-router";

// Placeholder: o detalhe do termo chega na T-012.
export const Route = createFileRoute("/_authenticated/terms/$termId")({
  component: TermDetailPage,
});

function TermDetailPage() {
  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">Termo</h1>
      <p className="text-muted-foreground">Em construção.</p>
    </section>
  );
}
