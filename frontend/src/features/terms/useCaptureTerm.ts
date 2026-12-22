import { useQueryClient } from "@tanstack/react-query";

import { $api } from "@/api/client";

import { invalidateTerms } from "./useTermMutations";

export function useCaptureTerm() {
  const queryClient = useQueryClient();
  return $api.useMutation("post", "/api/v1/terms", {
    onSuccess: async (data) => {
      await Promise.all([
        invalidateTerms(queryClient),
        queryClient.invalidateQueries({
          queryKey: [
            "get",
            "/api/v1/terms/{term_id}",
            { params: { path: { term_id: data.term.id } } },
          ],
        }),
      ]);
    },
  });
}
