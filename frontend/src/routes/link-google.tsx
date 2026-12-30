import { createFileRoute } from "@tanstack/react-router";

import { OpeningScreen } from "@/components/feedback/OpeningScreen";
import { LinkGoogleScreen } from "@/features/auth/LinkGoogleScreen";

export const Route = createFileRoute("/link-google")({
  component: LinkGoogleScreen,
  pendingComponent: OpeningScreen,
  pendingMs: 0,
  pendingMinMs: 0,
});
