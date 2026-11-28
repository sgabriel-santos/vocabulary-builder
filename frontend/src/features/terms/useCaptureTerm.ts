import { useQueryClient } from "@tanstack/react-query";

import { $api } from "@/api/client";

export function useCaptureTerm() {
  const queryClient = useQueryClient();
  return $api.useMutation("post", "/api/v1/terms", {
    onSuccess: async (data) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["get", "/api/v1/terms"] }),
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
