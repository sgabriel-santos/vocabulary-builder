import { useQueryClient } from "@tanstack/react-query";

import { $api } from "@/api/client";
import { LIST_KEY } from "@/features/terms/useTermMutations";

export function useReprocessFailed() {
  const queryClient = useQueryClient();
  return $api.useMutation("post", "/api/v1/terms/reprocess-failed", {
    onSuccess: () => queryClient.invalidateQueries({ queryKey: LIST_KEY }),
  });
}
