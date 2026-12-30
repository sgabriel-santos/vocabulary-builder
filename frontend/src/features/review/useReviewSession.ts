import { hashKey, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { $api } from "@/api/client";
import { invalidateProgress } from "@/features/progress/queries";
import { extractApiError } from "@/features/terms/error-messages";
import { invalidateTerms } from "@/features/terms/useTermMutations";

import {
  DELETED_MESSAGE,
  type Rating,
  STALE_MESSAGE,
  SUSPEND_ERROR_MESSAGE,
  UNDO_ERROR_MESSAGE,
  UNDO_UNAVAILABLE_MESSAGE,
} from "./labels";
import { setOpenAnswer } from "./open-answer";
import { useExerciseActions } from "./exercises/useExerciseActions";
import {
  type ExerciseReveal,
  type RecognitionCard,
  type ReviewSessionData,
  reviewSessionQueryOptions,
  SESSION_KEY,
} from "./session-query";
import { useSuspendCard } from "./useCardMutations";
import type { ReviewSounds } from "./useReviewSounds";

const GAP_OUTCOME = {
  correct: "correct",
  close_form: "correct",
  close_typo: "close",
  wrong: "wrong",
} as const;

/** Fase do cartão atual: `front` até responder, `answered` com o verso e a nota à mostra. */
interface CardState {
  key: string;
  answered: boolean;
  reveal: ExerciseReveal | null;
  switched: boolean;
  chosenIndex: number | null;
  hints: string[] | null;
  gapParts: string[] | null;
}

/**
 * Sessão sem estado no servidor: cada nota devolve a sessão recalculada, que substitui a do cache
 * (próximo cartão sem nova consulta; a contagem da navegação acompanha). O desfazer vale só
 * para a última nota e vive só no cliente: recarregar a tela o perde (RF-009).
 */
export function useReviewSession(extend: boolean, sounds?: ReviewSounds) {
  const queryClient = useQueryClient();
  const options = reviewSessionQueryOptions(extend);
  // Com um cartão na tela, a busca automática poderia trocá-lo e apagar a resposta aberta.
  const noCard = (query: { state: { data?: ReviewSessionData } }) => !query.state.data?.card;
  const session = useQuery({
    ...options,
    refetchOnWindowFocus: noCard,
    refetchOnReconnect: noCard,
  });
  const card = session.data?.card ?? null;
  // Versão no par: o mesmo cartão volta com outra versão (passo de minutos, recarga após 409).
  const cardKey = card ? `${card.card_id}:${String(card.version)}` : null;

  const [state, setState] = useState<CardState | null>(null);
  const [saveFailed, setSaveFailed] = useState<{ cardKey: string; offline: boolean } | null>(null);
  const [lastReviewId, setLastReviewId] = useState<string | null>(null);
  // Não volta a falso com o desfazer: a visita continua em foco.
  const [graded, setGraded] = useState(false);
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
    // No modo foco essas consultas não estão montadas: não há requisição entre cartões.
    void invalidateProgress(queryClient);
    void invalidateTerms(queryClient);
  }

  const grade = $api.useMutation("post", "/api/v1/cards/{card_id}/reviews", {
    onSuccess: (data, { body }) => {
      const presented = body.exercise?.presented;
      sounds?.graded({
        corrected:
          (presented === "multiple_choice" || presented === "gap") && !body.exercise?.switched,
        last: data.session.card === null,
      });
      replaceSession(data.session);
      setState(null);
      setLastReviewId(data.review_id);
      setGraded(true);
    },
  });
  const undoReview = $api.useMutation("post", "/api/v1/reviews/{review_id}/undo", {
    onSuccess: (data) => {
      replaceSession(data);
      setState(null);
      setLastReviewId(null);
    },
  });
  const suspendCard = useSuspendCard();
  const actions = useExerciseActions(() => {
    // `exercise_stale` vem de edição do enriquecimento, que não muda a versão do cartão:
    // sem zerar, o estado do exercício antigo continuaria valendo para o novo.
    setState(null);
    void session.refetch();
  });
  const busy = grade.isPending || undoReview.isPending || suspendCard.isPending || actions.pending;

  const current = state !== null && state.key === cardKey ? state : null;
  const answered = current?.answered ?? false;
  const switched = current?.switched ?? false;
  useEffect(() => {
    setOpenAnswer(answered);
    return () => {
      setOpenAnswer(false);
    };
  }, [answered]);
  const exercise = card?.exercise;

  let recognition: RecognitionCard | null = null;
  if (card && exercise?.type === "recognition") {
    const { card_id, version, leech, intervals } = card;
    const { term, front, back } = exercise;
    recognition = { card_id, version, leech, intervals, term, front, back };
  } else if (card && switched && current?.reveal) {
    const { card_id, version, leech, intervals } = card;
    const { term, front, back } = current.reveal;
    recognition = { card_id, version, leech, intervals, term, front, back };
  }

  function update(patch: Partial<CardState>) {
    if (cardKey === null) return;
    setState((previous) => ({
      key: cardKey,
      answered: false,
      reveal: null,
      switched: false,
      chosenIndex: null,
      hints: null,
      gapParts: null,
      ...(previous?.key === cardKey ? previous : {}),
      ...patch,
    }));
  }

  function target() {
    if (!card || cardKey === null) return null;
    return { cardId: card.card_id, version: card.version, cardKey };
  }

  /** Reconhecimento (ou trocado): local. Escuta: pede o verso ao servidor. Os demais não revelam. */
  function reveal() {
    if (!card || busy || answered) return;
    if (recognition) {
      update({ answered: true });
    } else if (exercise?.type === "listening") {
      const t = target();
      if (t)
        actions.reveal(t, { kind: "listening" }, (data) => {
          update({ answered: true, reveal: data });
        });
    }
  }

  function choose(index: number) {
    const t = target();
    if (!t || busy || answered || exercise?.type !== "multiple_choice") return;
    update({ chosenIndex: index });
    actions.reveal(t, { kind: "choice", choice_index: index }, (data) => {
      sounds?.answered(data.correct_index === index ? "correct" : "wrong");
      update({ answered: true, reveal: data, chosenIndex: index });
    });
  }

  function requestHint() {
    const t = target();
    if (!t || busy || answered || exercise?.type !== "gap") return;
    actions.hint(t, exercise.gap_sentence_id, (hints) => {
      update({ hints });
    });
  }

  function submitGap(parts: string[]) {
    const t = target();
    if (!t || busy || answered || exercise?.type !== "gap") return;
    actions.reveal(
      t,
      {
        kind: "gap",
        gap_sentence_id: exercise.gap_sentence_id,
        parts,
        hint_used: current?.hints != null,
      },
      (data) => {
        if (data.result) sounds?.answered(GAP_OUTCOME[data.result]);
        update({ answered: true, reveal: data, gapParts: parts });
      },
    );
  }

  function switchToRecognition() {
    const t = target();
    if (!t || busy || answered) return;
    // Depois de uma falha, a opção tocada antes não pode aparecer como em conferência.
    update({ chosenIndex: null });
    actions.reveal(t, { kind: "switch" }, (data) => {
      update({ switched: true, reveal: data, chosenIndex: null });
    });
  }

  const actionFailure = actions.failed?.cardKey === cardKey ? actions.failed : null;

  /** Repete a ação que falhou. A lacuna fica de fora: reenvia o texto do momento, pelo formulário. */
  function retry() {
    const action = actionFailure?.action;
    if (action?.kind === "choice") choose(action.choice_index);
    else if (action?.kind === "listening") reveal();
    else if (action?.kind === "switch") switchToRecognition();
  }

  function submit(rating: Rating) {
    if (!card || cardKey === null || !answered || busy) return;
    setSaveFailed(null);
    const presented = card.exercise;
    grade.mutate(
      {
        params: { path: { card_id: card.card_id } },
        body: {
          rating,
          duration_ms: Math.max(0, Math.round(performance.now() - shownAt.current)),
          version: card.version,
          extend,
          exercise:
            presented.type === "recognition"
              ? undefined
              : {
                  presented: presented.type,
                  switched,
                  choice_index:
                    presented.type === "multiple_choice" && !switched
                      ? current?.chosenIndex
                      : undefined,
                  gap_sentence_id: presented.type === "gap" ? presented.gap_sentence_id : undefined,
                  parts: presented.type === "gap" && !switched ? current?.gapParts : undefined,
                  hint_used: current?.hints != null,
                },
        },
      },
      {
        onError: (error) => {
          const code = extractApiError(error)?.code;
          if (code === "card_stale" || code === "card_not_found") {
            toast(code === "card_stale" ? STALE_MESSAGE : DELETED_MESSAGE);
            void session.refetch();
          } else {
            setSaveFailed({ cardKey, offline: !navigator.onLine });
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
          void invalidateTerms(queryClient);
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
    answered,
    switched,
    recognition,
    exerciseReveal: current?.reveal ?? null,
    chosenIndex: current?.chosenIndex ?? null,
    hints: current?.hints ?? null,
    gapParts: current?.gapParts ?? null,
    actionFailure,
    retry,
    reveal,
    choose,
    switchToRecognition,
    requestHint,
    submitGap,
    submit,
    submitting: busy,
    checking: actions.pending,
    savingRating: grade.isPending ? grade.variables.body.rating : null,
    saveFailure: saveFailed?.cardKey === cardKey ? saveFailed : null,
    canUndo: lastReviewId !== null,
    undo,
    suspend,
    graded,
  };
}
