import { createFileRoute, Link } from "@tanstack/react-router";

import { buttonVariants } from "@/components/ui/button";
import { validateHistorySearch } from "@/features/practice/history-search";
import { RoundList } from "@/features/practice/RoundList";

export const Route = createFileRoute("/_authenticated/practice/history")({
  validateSearch: validateHistorySearch,
  component: PracticeHistoryPage,
});

function PracticeHistoryPage() {
  const { page } = Route.useSearch();
  const navigate = Route.useNavigate();
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="mr-auto text-2xl font-semibold">Histórico</h1>
        <Link to="/practice" className={buttonVariants({ variant: "ghost", size: "sm" })}>
          Praticar
        </Link>
      </div>
      <RoundList
        page={page}
        onPageChange={(next) => {
          void navigate({ search: { page: next } });
        }}
      />
    </section>
  );
}
