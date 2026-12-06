import { createFileRoute } from "@tanstack/react-router";

import { ReviewHome } from "@/features/review/ReviewHome";

export const Route = createFileRoute("/_authenticated/")({
  component: ReviewHome,
});
