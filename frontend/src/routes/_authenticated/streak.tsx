import { createFileRoute } from "@tanstack/react-router";

import { StreakScreen } from "@/features/progress/StreakScreen";

export const Route = createFileRoute("/_authenticated/streak")({
  component: StreakScreen,
});
