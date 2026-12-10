import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { toast } from "sonner";

import { $api } from "@/api/client";

import { ROUNDS_KEY, TERM_DETAILS_KEY } from "./useSubmitAttempt";

/** Mesma chave que o `$api.useQuery` do detalhe da rodada gera. */
export function roundDetailKey(roundId: string) {
  return [
    "get",
    "/api/v1/practice/rounds/{round_id}",
    { params: { path: { round_id: roundId } } },
  ] as const;
}

/** RF-017: exclui a rodada e volta para o histórico. */
export function useDeleteRound(roundId: string) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  return $api.useMutation("delete", "/api/v1/practice/rounds/{round_id}", {
    onSuccess: async () => {
      toast.success("Rodada excluída.");
      await navigate({ to: "/practice/history" });
      // Só depois de sair do detalhe: com a tela montada, a query seria refeita e daria 404.
      queryClient.removeQueries({ queryKey: roundDetailKey(roundId) });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ROUNDS_KEY }),
        // A seção "Frases que você escreveu" dos termos da rodada.
        queryClient.invalidateQueries({ queryKey: TERM_DETAILS_KEY }),
      ]);
    },
  });
}
