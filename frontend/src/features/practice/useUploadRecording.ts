import { useMutation, useQueryClient } from "@tanstack/react-query";

import { ApiError } from "@/api/client";
import { fetchWithTimeout } from "@/api/request-timeout";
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
  const request = new Request(url, {
    method: "PUT",
    body: blob,
    headers: { "Content-Type": blob.type },
    credentials: "same-origin",
  });
  const response = await fetchWithTimeout(request);
  const body: unknown = await response.json().catch(() => undefined);
  if (!response.ok) throw new ApiError(response.status, body);
  return body as Recording;
}

interface UploadCallbacks {
  onSaved: (recording: Recording, attemptId: string) => void;
  onError: () => void;
}

/** `PUT /practice/attempts/{id}/recording`; o histórico passa a ter a gravação nova. */
export function useUploadRecording({ onSaved, onError }: UploadCallbacks) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: uploadRecording,
    // Aqui, e não no `mutate`: o envio pode terminar com o gravador já desmontado.
    onSuccess: (saved, { attemptId }) => {
      onSaved(saved, attemptId);
      void queryClient.invalidateQueries({ queryKey: ROUNDS_KEY });
      void queryClient.invalidateQueries({ queryKey: ROUND_DETAIL_KEY });
    },
    onError,
  });
}
