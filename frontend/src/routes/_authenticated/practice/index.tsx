import { createFileRoute } from "@tanstack/react-router";

import { PracticeScreen } from "@/features/practice/PracticeScreen";

export const Route = createFileRoute("/_authenticated/practice/")({
  component: PracticeScreen,
});
