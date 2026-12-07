import { $api } from "@/api/client";
import { useRefreshTerm } from "@/features/terms/useTermMutations";

/** RF-004: o detalhe é recarregado para mostrar o áudio de volta à fila. */
export function useRetryAudio(termId: string) {
  const refresh = useRefreshTerm(termId);
  return $api.useMutation("post", "/api/v1/audio/{clip_id}/retry", { onSuccess: refresh });
}
