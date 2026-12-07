import { hashKey, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { $api } from "@/api/client";
import { extractApiError } from "@/features/terms/error-messages";

import {
  DELETED_MESSAGE,
  type Rating,
  STALE_MESSAGE,
  SUSPEND_ERROR_MESSAGE,
  UNDO_ERROR_MESSAGE,
  UNDO_UNAVAILABLE_MESSAGE,
} from "./labels";
import { type ReviewSessionData, reviewSessionQueryOptions, SESSION_KEY } from "./session-query";
import { useSuspendCard } from "./useCardMutations";

/**
 * Sessão sem estado no servidor: cada nota devolve a sessão recalculada, que substitui a do cache
 * (próximo cartão sem nova consulta; a contagem da navegação acompanha). O desfazer vale só
 * para a última nota e vive só no cliente: recarregar a tela o perde (RF-009).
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

  function replaceSession(data: ReviewSessionData) {
    queryClient.setQueryData(options.queryKey, data);
    const current = hashKey(options.queryKey);
    void queryClient.invalidateQueries({
      queryKey: SESSION_KEY,
      predicate: (query) => query.queryHash !== current,
    });
  }

  const grade = $api.useMutation("post", "/api/v1/cards/{card_id}/reviews", {
    onSuccess: (data) => {
      replaceSession(data.session);
      setLastReviewId(data.review_id);
    },
  });
  const undoReview = $api.useMutation("post", "/api/v1/reviews/{review_id}/undo", {
    onSuccess: (data) => {
      replaceSession(data);
      setLastReviewId(null);
    },
  });
  const suspendCard = useSuspendCard();
  const busy = grade.isPending || undoReview.isPending || suspendCard.isPending;

  const revealed = cardKey !== null && revealedKey === cardKey;

  function reveal() {
    if (cardKey !== null) setRevealedKey(cardKey);
  }

  function submit(rating: Rating) {
    if (!card || !revealed || busy) return;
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

  function undo() {
    if (lastReviewId === null || busy) return;
    undoReview.mutate(
      { params: { path: { review_id: lastReviewId } }, body: { extend } },
      {
        onError: (error) => {
          const code = extractApiError(error)?.code;
          if (code === "undo_unavailable" || code === "review_not_found") {
            setLastReviewId(null);
            toast(UNDO_UNAVAILABLE_MESSAGE);
            void session.refetch();
          } else {
            toast.error(UNDO_ERROR_MESSAGE);
          }
        },
      },
    );
  }

  function suspend() {
    if (!card || busy) return;
    suspendCard.mutate(
      { params: { path: { card_id: card.card_id } }, body: { suspended: true } },
      {
        onSuccess: () => {
          void queryClient.invalidateQueries({ queryKey: SESSION_KEY });
        },
        onError: (error) => {
          if (extractApiError(error)?.code === "card_not_found") {
            toast(DELETED_MESSAGE);
            void session.refetch();
          } else {
            toast.error(SUSPEND_ERROR_MESSAGE);
          }
        },
      },
    );
  }

  return {
    session,
    card,
    cardKey,
    revealed,
    reveal,
    submit,
    submitting: busy,
    saveFailed: cardKey !== null && failedKey === cardKey && !grade.isPending,
    canUndo: lastReviewId !== null,
    undo,
    suspend,
  };
}
