import { createFileRoute } from "@tanstack/react-router";

import { CaptureForm } from "@/features/terms/CaptureForm";

const MAX_TERM_LENGTH = 200;

export const Route = createFileRoute("/_authenticated/capture")({
  validateSearch: (search: Record<string, unknown>): { term?: string } =>
    typeof search.term === "string" && search.term.length <= MAX_TERM_LENGTH
      ? { term: search.term }
      : {},
  component: CapturePage,
});

function CapturePage() {
  const { term } = Route.useSearch();
  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">Capturar termo</h1>
      <CaptureForm initialTerm={term} />
    </section>
  );
}
