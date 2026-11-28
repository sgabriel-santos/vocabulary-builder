import { createFileRoute } from "@tanstack/react-router";

// Placeholder: a tela de importação chega na T-013.
export const Route = createFileRoute("/_authenticated/import")({
  component: ImportPage,
});

function ImportPage() {
  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">Importar lista</h1>
      <p className="text-muted-foreground">Em construção.</p>
    </section>
  );
}
