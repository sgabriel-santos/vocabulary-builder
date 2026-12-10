import { useMutation, useQueryClient } from "@tanstack/react-query";

import { ApiError } from "@/api/client";
import type { components } from "@/api/schema";

import { ROUNDS_KEY } from "./useSubmitAttempt";

type Recording = components["schemas"]["RecordingOut"];

const ROUND_DETAIL_KEY = ["get", "/api/v1/practice/rounds/{round_id}"] as const;

interface UploadVariables {
  attemptId: string;
  blob: Blob;
}

// Corpo binário cru: o client gerado serializa o corpo como JSON.
async function uploadRecording({ attemptId, blob }: UploadVariables): Promise<Recording> {
  const url = new URL(`/api/v1/practice/attempts/${attemptId}/recording`, window.location.origin);
  const response = await fetch(url, {
    method: "PUT",
    body: blob,
    headers: { "Content-Type": blob.type },
    credentials: "same-origin",
  });
  const body: unknown = await response.json().catch(() => undefined);
  if (!response.ok) throw new ApiError(response.status, body);
  return body as Recording;
}

/** `PUT /practice/attempts/{id}/recording`; o histórico passa a ter a gravação nova. */
export function useUploadRecording() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: uploadRecording,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ROUNDS_KEY });
      void queryClient.invalidateQueries({ queryKey: ROUND_DETAIL_KEY });
    },
  });
}
