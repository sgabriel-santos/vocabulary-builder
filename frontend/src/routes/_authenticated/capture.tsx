import { createFileRoute, redirect } from "@tanstack/react-router";

import { CaptureScreen } from "@/features/terms/CaptureScreen";
import { isDesktopViewport } from "@/lib/useIsDesktop";

const MAX_TERM_LENGTH = 200;

export const Route = createFileRoute("/_authenticated/capture")({
  validateSearch: (search: Record<string, unknown>): { term?: string; tab?: "list" } => ({
    ...(typeof search.term === "string" && search.term.length <= MAX_TERM_LENGTH
      ? { term: search.term }
      : {}),
    ...(search.tab === "list" ? { tab: "list" as const } : {}),
  }),
  beforeLoad: ({ search }) => {
    if (search.tab === "list" && isDesktopViewport()) {
      // eslint-disable-next-line @typescript-eslint/only-throw-error -- padrão do TanStack Router
      throw redirect({ to: "/import", replace: true });
    }
  },
  component: CapturePage,
});

function CapturePage() {
  const { term, tab } = Route.useSearch();
  const navigate = Route.useNavigate();
  return (
    <CaptureScreen
      initialTerm={term}
      tab={tab ?? "one"}
      onTabChange={(next) => {
        void navigate({
          search: (previous) => ({ ...previous, tab: next === "list" ? next : undefined }),
          replace: true,
        });
      }}
    />
  );
}
