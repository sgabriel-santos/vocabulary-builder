import { createFileRoute } from "@tanstack/react-router";

import { validateTermListSearch } from "@/features/terms/search-params";
import { TermList } from "@/features/terms/TermList";

export const Route = createFileRoute("/_authenticated/terms/")({
  validateSearch: validateTermListSearch,
  component: TermsPage,
});

function TermsPage() {
  const search = Route.useSearch();
  const navigate = Route.useNavigate();

  return (
    <TermList
      {...search}
      onSearchChange={(change) => {
        void navigate({ search: (prev) => ({ ...prev, ...change }), replace: true });
      }}
    />
  );
}
