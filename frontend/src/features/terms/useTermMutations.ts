import { type QueryClient, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { toast } from "sonner";

import { $api } from "@/api/client";
import { SESSION_KEY } from "@/features/review/session-query";

export const LIST_KEY = ["get", "/api/v1/terms"] as const;

export const COUNTS_KEY = ["get", "/api/v1/terms/counts"] as const;

/** A lista e as contagens por estado. */
export function invalidateTerms(queryClient: QueryClient) {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: LIST_KEY }),
    queryClient.invalidateQueries({ queryKey: COUNTS_KEY }),
  ]);
}

/** Mesma chave que o `$api.useQuery` do detalhe gera. */
export function termDetailKey(termId: string) {
  return ["get", "/api/v1/terms/{term_id}", { params: { path: { term_id: termId } } }] as const;
}

/** Recarrega a lista, as contagens e o detalhe do termo. */
export function useRefreshTerm(termId: string) {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      invalidateTerms(queryClient),
      queryClient.invalidateQueries({ queryKey: termDetailKey(termId) }),
    ]);
}

export function useUpdateTerm(termId: string) {
  const invalidate = useRefreshTerm(termId);
  return $api.useMutation("patch", "/api/v1/terms/{term_id}", { onSuccess: invalidate });
}

export function useDeleteTerm(termId: string) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  return $api.useMutation("delete", "/api/v1/terms/{term_id}", {
    onSuccess: async () => {
      toast.success("Termo excluído.");
      await navigate({ to: "/terms" });
      // Só depois de sair do detalhe: com a tela montada, a query seria refeita e daria 404.
      queryClient.removeQueries({ queryKey: termDetailKey(termId) });
      await Promise.all([
        invalidateTerms(queryClient),
        queryClient.invalidateQueries({ queryKey: SESSION_KEY }),
      ]);
    },
  });
}

export function useUpdateOccurrence(termId: string) {
  const invalidate = useRefreshTerm(termId);
  return $api.useMutation("put", "/api/v1/terms/{term_id}/occurrences/{occurrence_id}", {
    onSuccess: invalidate,
  });
}

export function useDeleteOccurrence(termId: string) {
  const invalidate = useRefreshTerm(termId);
  return $api.useMutation("delete", "/api/v1/terms/{term_id}/occurrences/{occurrence_id}", {
    onSuccess: invalidate,
  });
}
