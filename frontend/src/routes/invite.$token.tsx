import { createFileRoute } from "@tanstack/react-router";

import { OpeningScreen } from "@/components/feedback/OpeningScreen";
import { InviteScreen } from "@/features/signup/InviteScreen";

interface InviteSearch {
  step?: 2 | undefined;
  /** Como a pessoa voltou do Google (§6.6). */
  google?: "ok" | "failed" | undefined;
}

export const Route = createFileRoute("/invite/$token")({
  validateSearch: (search: Record<string, unknown>): InviteSearch => ({
    // `undefined` explícito: se a chave faltar, o router mantém o valor original da URL.
    step: search.step === 2 ? 2 : undefined,
    google: search.google === "ok" || search.google === "failed" ? search.google : undefined,
  }),
  component: InvitePage,
  pendingComponent: OpeningScreen,
  pendingMs: 0,
  pendingMinMs: 0,
});

function InvitePage() {
  const { token } = Route.useParams();
  const { step, google } = Route.useSearch();
  return <InviteScreen key={token} token={token} step={step} google={google} />;
}
