import { useEffect } from "react";

import { $api } from "@/api/client";
import { leavePage } from "@/lib/leave-page";

interface GoogleStart {
  inviteToken?: string | undefined;
  returnTo?: string | undefined;
}

/** A ida ao Google (RF-019, RF-020). */
export function useGoogleStart({ inviteToken, returnTo }: GoogleStart) {
  const mutation = $api.useMutation("post", "/api/v1/auth/google/start", {
    onSuccess: ({ authorization_url }) => {
      leavePage(authorization_url);
    },
  });
  const { reset } = mutation;

  // Voltar pelo histórico restaura a página como estava, ainda esperando o Google.
  useEffect(() => {
    function restore(event: PageTransitionEvent) {
      if (event.persisted) reset();
    }
    window.addEventListener("pageshow", restore);
    return () => {
      window.removeEventListener("pageshow", restore);
    };
  }, [reset]);

  return {
    start: () => {
      mutation.mutate({
        body: { invite_token: inviteToken ?? null, return_to: returnTo ?? null },
      });
    },
    waiting: mutation.isPending || mutation.isSuccess,
    error: mutation.error,
    reset,
  };
}
