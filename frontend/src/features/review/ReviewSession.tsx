import { Undo2Icon } from "lucide-react";
import { useEffect } from "react";

import { $api } from "@/api/client";
import { Button } from "@/components/ui/button";
import { audioPlayer } from "@/features/audio/audio-player";
import { prefetchAudio } from "@/features/audio/prefetch";
import { useAutoplay } from "@/features/audio/useAutoplay";

import { CardBack } from "./CardBack";
import { CardFront } from "./CardFront";
import { CardMenu } from "./CardMenu";
import { GradeButtons } from "./GradeButtons";
import { GradeHelp } from "./GradeHelp";
import { NON_RECOGNITION_NOTICE, SAVE_ERROR_MESSAGE, SWITCH_TO_RECOGNITION } from "./labels";
import { SessionSummary } from "./SessionSummary";
import { useReviewHotkeys } from "./useReviewHotkeys";
import type { RecognitionCard, ReviewCard } from "./session-query";
import { useReviewSession } from "./useReviewSession";

function frontAudios(card: ReviewCard | null) {
  const exercise = card?.exercise;
  if (exercise?.type === "recognition" || exercise?.type === "multiple_choice") {
    return { term: exercise.term.audio, front: exercise.front?.audio };
  }
  if (exercise?.type === "listening") return { term: undefined, front: exercise.front_audio };
  return { term: undefined, front: undefined };
}

function flatten(card: ReviewCard): RecognitionCard | null {
  const { exercise, ...rest } = card;
  if (exercise.type !== "recognition") return null;
  return { ...rest, term: exercise.term, front: exercise.front, back: exercise.back };
}

export function ReviewSession({ extend }: { extend: boolean }) {
  const {
    session,
    card,
    cardKey,
    revealed,
    reveal,
    submit,
    submitting,
    saveFailed,
    canUndo,
    undo,
    suspend,
  } = useReviewSession(extend);

  useReviewHotkeys({ revealed, onReveal: reveal, onGrade: submit });

  const settings = $api.useQuery("get", "/api/v1/settings");
  useAutoplay({
    cardKey,
    revealed,
    term: frontAudios(card).term,
    front: frontAudios(card).front,
    settings: settings.data,
  });

  // Cada resposta traz a sessão nova: aquece o cartão atual e o próximo provável (RF-009).
  const data = session.data;
  useEffect(() => {
    if (!data) return;
    const current = data.card;
    const audios = frontAudios(current);
    const exercise = current?.exercise;
    prefetchAudio([
      audios.term,
      audios.front,
      ...(exercise?.type === "recognition"
        ? exercise.back.senses.map((sense) => sense.example?.audio)
        : []),
      ...data.upcoming_audio,
    ]);
  }, [data]);

  useEffect(
    () => () => {
      audioPlayer.stop();
    },
    [cardKey],
  );

  if (session.isPending) {
    return <p className="text-muted-foreground">Carregando…</p>;
  }
  if (session.isError) {
    return (
      <div role="alert" className="space-y-2">
        <p className="text-destructive">Não foi possível carregar a revisão.</p>
        <Button
          variant="outline"
          size="sm"
          onClick={() => {
            void session.refetch();
          }}
        >
          Tentar novamente
        </Button>
      </div>
    );
  }

  const undoButton = canUndo && (
    <Button variant="ghost" size="sm" disabled={submitting} onClick={undo}>
      <Undo2Icon />
      Desfazer
    </Button>
  );

  if (!card) {
    return (
      <section className="space-y-4">
        {undoButton}
        <SessionSummary summary={session.data.summary} />
      </section>
    );
  }

  const recognition = flatten(card);
  if (!recognition) {
    return (
      <section className="space-y-6">
        <p role="status" className="text-muted-foreground">
          {NON_RECOGNITION_NOTICE}
        </p>
        <Button variant="outline" disabled>
          {SWITCH_TO_RECOGNITION}
        </Button>
      </section>
    );
  }

  return (
    <section className="space-y-6">
      <div className="flex min-h-9 items-center justify-between gap-2">
        <div>{undoButton}</div>
        <CardMenu disabled={submitting} onSuspend={suspend} />
      </div>
      {revealed ? (
        <>
          <CardFront card={recognition} />
          <CardBack card={recognition} busy={submitting} onSuspend={suspend} />
          {saveFailed && (
            <p role="alert" className="text-destructive text-sm">
              {SAVE_ERROR_MESSAGE}
            </p>
          )}
          <GradeButtons intervals={card.intervals} disabled={submitting} onGrade={submit} />
        </>
      ) : (
        <CardFront card={recognition} onReveal={reveal} />
      )}
      <GradeHelp />
    </section>
  );
}
