import { createFileRoute } from "@tanstack/react-router";

import { PracticeRoute } from "@/features/practice/PracticeRoute";

export const Route = createFileRoute("/_authenticated/practice/")({
  component: PracticeRoute,
});
