import { createFileRoute } from "@tanstack/react-router";

import { BulkImport } from "@/features/terms/BulkImport";

export const Route = createFileRoute("/_authenticated/import")({
  component: ImportPage,
});

function ImportPage() {
  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">Importar lista</h1>
      <BulkImport />
    </section>
  );
}
