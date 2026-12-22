import { createFileRoute } from "@tanstack/react-router";

import { PageHeader } from "@/components/layout/PageHeader";
import { validateHistorySearch } from "@/features/practice/history-search";
import { RoundList } from "@/features/practice/RoundList";
import { useIsDesktop } from "@/lib/useIsDesktop";

export const Route = createFileRoute("/_authenticated/practice/history")({
  validateSearch: validateHistorySearch,
  component: PracticeHistoryPage,
});

function PracticeHistoryPage() {
  const { page } = Route.useSearch();
  const isDesktop = useIsDesktop();
  const navigate = Route.useNavigate();
  return (
    <section className="flex flex-col gap-3.5">
      <PageHeader
        title={isDesktop ? "Histórico da prática" : "Histórico"}
        backTo="/practice"
        desktopBack
      />
      <RoundList
        page={page}
        onPageChange={(next) => {
          void navigate({ search: { page: next } });
        }}
      />
    </section>
  );
}
