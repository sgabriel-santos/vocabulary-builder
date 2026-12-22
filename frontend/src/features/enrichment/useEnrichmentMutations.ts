import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";

import { $api } from "@/api/client";
import { SESSION_KEY } from "@/features/review/session-query";
import { invalidateTerms, termDetailKey, useRefreshTerm } from "@/features/terms/useTermMutations";

export function useReprocessFailed() {
  const queryClient = useQueryClient();
  return $api.useMutation("post", "/api/v1/terms/reprocess-failed", {
    onSuccess: () => invalidateTerms(queryClient),
  });
}

export function useEditEnrichment(termId: string) {
  const invalidate = useRefreshTerm(termId);
  return $api.useMutation("patch", "/api/v1/terms/{term_id}/enrichment", {
    onSuccess: invalidate,
  });
}

export function useReprocessTerm(termId: string) {
  const invalidate = useRefreshTerm(termId);
  return $api.useMutation("post", "/api/v1/terms/{term_id}/reprocess", { onSuccess: invalidate });
}

export function useAddSentence(termId: string) {
  const invalidate = useRefreshTerm(termId);
  return $api.useMutation("post", "/api/v1/terms/{term_id}/sentences", { onSuccess: invalidate });
}

export function useEditSentence(termId: string) {
  const invalidate = useRefreshTerm(termId);
  return $api.useMutation("patch", "/api/v1/terms/{term_id}/sentences/{sentence_id}", {
    onSuccess: invalidate,
  });
}

export function useDeleteSentence(termId: string) {
  const invalidate = useRefreshTerm(termId);
  return $api.useMutation("delete", "/api/v1/terms/{term_id}/sentences/{sentence_id}", {
    onSuccess: invalidate,
  });
}

export function useDismissMerge(termId: string) {
  const invalidate = useRefreshTerm(termId);
  return $api.useMutation("post", "/api/v1/terms/{term_id}/merge/dismiss", {
    onSuccess: invalidate,
  });
}

/** O termo absorvido deixa de existir: vai para o sobrevivente antes de limpar o cache dele. */
export function useMergeTerm(termId: string) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  return $api.useMutation("post", "/api/v1/terms/{term_id}/merge", {
    onSuccess: async (survivor) => {
      queryClient.setQueryData(termDetailKey(survivor.id), survivor);
      await navigate({ to: "/terms/$termId", params: { termId: survivor.id } });
      queryClient.removeQueries({ queryKey: termDetailKey(termId) });
      await Promise.all([
        invalidateTerms(queryClient),
        queryClient.invalidateQueries({ queryKey: SESSION_KEY }),
      ]);
    },
  });
}
