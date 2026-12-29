import { fetchWithTimeout } from "@/api/request-timeout";
import type { components } from "@/api/schema";

import { audioUrl } from "./audio-url";

type AudioRef = components["schemas"]["AudioRefOut"];

const warmed = new Set<string>();

/**
 * Baixa os áudios prontos para o cache HTTP do navegador (RF-009); o `<audio>` reaproveita a
 * resposta (`Cache-Control: immutable`). Melhor tentativa: erros são ignorados.
 */
export function prefetchAudio(refs: readonly (AudioRef | null | undefined)[]): void {
  for (const ref of refs) {
    if (ref?.status !== "ready" || ref.clip_id === null) continue;
    const url = audioUrl(ref.clip_id);
    if (warmed.has(url)) continue;
    warmed.add(url);
    const request = new Request(new URL(url, window.location.origin), {
      credentials: "same-origin",
    });
    fetchWithTimeout(request)
      .then((response) => {
        if (!response.ok) throw new Error(String(response.status));
      })
      .catch(() => {
        warmed.delete(url);
      });
  }
}

export function resetPrefetchedAudio(): void {
  warmed.clear();
}
