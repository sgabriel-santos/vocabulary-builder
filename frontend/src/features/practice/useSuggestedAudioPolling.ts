import { useState } from "react";

import { $api } from "@/api/client";
import type { components } from "@/api/schema";
import { AUDIO_POLL_MAX_MS, POLL_INTERVAL_MS } from "@/features/enrichment/polling";

type Attempt = components["schemas"]["AttemptOut"];
type AudioRef = components["schemas"]["AudioRefOut"];
type RoundDetail = components["schemas"]["RoundDetailOut"];

function audioOf(round: RoundDetail | undefined, attemptId: string): AudioRef | undefined {
  return round?.attempts.find((attempt) => attempt.id === attemptId)?.suggested_audio;
}

/**
 * RF-011: o áudio da versão sugerida chega pronto no caso comum; enquanto estiver "gerando"
 * (TTS lento ou falho no envio, trava mensal), o detalhe da rodada é consultado de novo, até
 * `AUDIO_POLL_MAX_MS`. Quem usa deve trocar de instância (`key`) a cada tentativa nova.
 */
export function useSuggestedAudioPolling(roundId: string, attempt: Attempt) {
  // Início da espera atual; `null` sem nada a esperar (a consulta fica desligada).
  const [since, setSince] = useState<number | null>(() =>
    attempt.suggested_audio.status === "generating" ? Date.now() : null,
  );
  const query = $api.useQuery(
    "get",
    "/api/v1/practice/rounds/{round_id}",
    { params: { path: { round_id: roundId } } },
    {
      enabled: since !== null,
      refetchInterval: (current) => {
        if (since === null) return false;
        const audio = audioOf(current.state.data, attempt.id);
        if (audio !== undefined && audio.status !== "generating") return false;
        return Date.now() - since < AUDIO_POLL_MAX_MS ? POLL_INTERVAL_MS : false;
      },
    },
  );

  const audio = audioOf(query.data, attempt.id) ?? attempt.suggested_audio;

  /** Depois de "Gerar áudio de novo": o áudio volta à fila e a espera recomeça. */
  async function refresh() {
    setSince(Date.now());
    await query.refetch();
  }

  return { audio, refresh };
}
