import { $api } from "@/api/client";

/** RF-004: quem mostra o áudio recarrega a tela para exibi-lo de volta à fila. */
export function useRetryAudio(onRefresh: () => Promise<unknown>) {
  return $api.useMutation("post", "/api/v1/audio/{clip_id}/retry", { onSuccess: onRefresh });
}
