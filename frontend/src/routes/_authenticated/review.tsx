import { createFileRoute } from "@tanstack/react-router";

import { ReviewSession } from "@/features/review/ReviewSession";
import { validateReviewSearch } from "@/features/review/search-params";

export const Route = createFileRoute("/_authenticated/review")({
  validateSearch: validateReviewSearch,
  component: ReviewPage,
});

function ReviewPage() {
  const { extend } = Route.useSearch();
  return <ReviewSession key={String(extend)} extend={extend} />;
}
