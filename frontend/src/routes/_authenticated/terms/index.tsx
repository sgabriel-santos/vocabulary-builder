import { createFileRoute } from "@tanstack/react-router";

import { validateTermListSearch } from "@/features/terms/search-params";
import { TermList } from "@/features/terms/TermList";
import { TermListToolbar } from "@/features/terms/TermListToolbar";

export const Route = createFileRoute("/_authenticated/terms/")({
  validateSearch: validateTermListSearch,
  component: TermsPage,
});

function TermsPage() {
  const { q, sort, status, mastery } = Route.useSearch();
  const navigate = Route.useNavigate();

  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">Termos</h1>
      <TermListToolbar
        q={q}
        sort={sort}
        status={status}
        mastery={mastery}
        onQChange={(next) => {
          void navigate({ search: (prev) => ({ ...prev, q: next }), replace: true });
        }}
        onSortChange={(next) => {
          void navigate({ search: (prev) => ({ ...prev, sort: next }), replace: true });
        }}
        onStatusChange={(next) => {
          void navigate({ search: (prev) => ({ ...prev, status: next }), replace: true });
        }}
        onMasteryChange={(next) => {
          void navigate({ search: (prev) => ({ ...prev, mastery: next }), replace: true });
        }}
      />
      <TermList q={q.trim()} sort={sort} status={status} mastery={mastery} />
    </section>
  );
}
