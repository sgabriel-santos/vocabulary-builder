import { createFileRoute } from "@tanstack/react-router";

import { $api } from "@/api/client";
import { OpeningError, OpeningScreen } from "@/components/feedback/OpeningScreen";
import { AuthFrame } from "@/features/auth/AuthFrame";
import { requireUser } from "@/features/auth/require-user";
import { languagesQueryOptions } from "@/features/languages/useLanguages";
import { InterestsStep } from "@/features/signup/InterestsStep";
import { SignupDone } from "@/features/signup/SignupDone";

interface WelcomeSearch {
  /** Interesses gravados ou pulados: a tela final. */
  done?: true | undefined;
}

export const Route = createFileRoute("/welcome")({
  validateSearch: (search: Record<string, unknown>): WelcomeSearch => ({
    done: search.done === true ? true : undefined,
  }),
  beforeLoad: ({ context, location }) => requireUser(context.queryClient, location.href),
  // Interesses e idioma chegam antes da tela; se uma consulta falhar, ela abre sem o dado.
  loader: async ({ context }) => {
    await Promise.allSettled([
      context.queryClient.query($api.queryOptions("get", "/api/v1/settings")),
      context.queryClient.query(languagesQueryOptions()),
    ]);
  },
  component: WelcomePage,
  pendingComponent: OpeningScreen,
  pendingMs: 0,
  pendingMinMs: 0,
  errorComponent: OpeningError,
  codeSplitGroupings: [["component"]],
});

function WelcomePage() {
  const navigate = Route.useNavigate();
  const { done } = Route.useSearch();
  return (
    <AuthFrame variant="steps" wide={!done}>
      {done ? (
        <SignupDone />
      ) : (
        <InterestsStep onDone={() => void navigate({ search: { done: true }, replace: true })} />
      )}
    </AuthFrame>
  );
}
