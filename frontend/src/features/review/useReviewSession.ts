import { hashKey, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { $api } from "@/api/client";
import { extractApiError } from "@/features/terms/error-messages";

import { DELETED_MESSAGE, type Rating, STALE_MESSAGE } from "./labels";
import { reviewSessionQueryOptions, SESSION_KEY } from "./session-query";

/**
 * Sessão sem estado no servidor: cada nota devolve a sessão recalculada, que substitui a do cache
 * (próximo cartão sem nova consulta; a contagem da navegação acompanha).
 */
export function useReviewSession(extend: boolean) {
  const queryClient = useQueryClient();
  const options = reviewSessionQueryOptions(extend);
  const session = useQuery(options);
  const card = session.data?.card ?? null;
  // Versão no par: o mesmo cartão volta com outra versão (passo de minutos, recarga após 409).
  const cardKey = card ? `${card.card_id}:${String(card.version)}` : null;

  const [revealedKey, setRevealedKey] = useState<string | null>(null);
  const [failedKey, setFailedKey] = useState<string | null>(null);
  const [lastReviewId, setLastReviewId] = useState<string | null>(null);
  const shownAt = useRef(0);

  useEffect(() => {
    shownAt.current = performance.now();
  }, [cardKey]);

  const grade = $api.useMutation("post", "/api/v1/cards/{card_id}/reviews", {
    onSuccess: (data) => {
      queryClient.setQueryData(options.queryKey, data.session);
      setLastReviewId(data.review_id);
      const current = hashKey(options.queryKey);
      void queryClient.invalidateQueries({
        queryKey: SESSION_KEY,
        predicate: (query) => query.queryHash !== current,
      });
    },
  });

  const revealed = cardKey !== null && revealedKey === cardKey;

  function reveal() {
    if (cardKey !== null) setRevealedKey(cardKey);
  }

  function submit(rating: Rating) {
    if (!card || !revealed || grade.isPending) return;
    const key = cardKey;
    grade.mutate(
      {
        params: { path: { card_id: card.card_id } },
        body: {
          rating,
          duration_ms: Math.max(0, Math.round(performance.now() - shownAt.current)),
          version: card.version,
          extend,
        },
      },
      {
        onError: (error) => {
          const code = extractApiError(error)?.code;
          if (code === "card_stale" || code === "card_not_found") {
            toast(code === "card_stale" ? STALE_MESSAGE : DELETED_MESSAGE);
            void session.refetch();
          } else {
            setFailedKey(key);
          }
        },
      },
    );
  }

  return {
    session,
    card,
    revealed,
    reveal,
    submit,
    submitting: grade.isPending,
    saveFailed: cardKey !== null && failedKey === cardKey && !grade.isPending,
    lastReviewId,
  };
}
