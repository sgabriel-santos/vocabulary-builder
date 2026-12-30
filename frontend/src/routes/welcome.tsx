import { createFileRoute } from "@tanstack/react-router";

import { $api } from "@/api/client";
import { OpeningError, OpeningScreen } from "@/components/feedback/OpeningScreen";
import { AuthFrame } from "@/features/auth/AuthFrame";
import { requireUser } from "@/features/auth/require-user";
import { InterestsStep } from "@/features/signup/InterestsStep";

export const Route = createFileRoute("/welcome")({
  beforeLoad: ({ context, location }) => requireUser(context.queryClient, location.href),
  // Os interesses gravados chegam antes da tela; se a consulta falhar, o passo abre vazio.
  loader: async ({ context }) => {
    await context.queryClient
      .query($api.queryOptions("get", "/api/v1/settings"))
      .catch(() => undefined);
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
  return (
    <AuthFrame variant="steps" wide>
      <InterestsStep onDone={() => void navigate({ to: "/", replace: true })} />
    </AuthFrame>
  );
}
