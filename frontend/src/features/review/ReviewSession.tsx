import { Undo2Icon } from "lucide-react";
import { useEffect } from "react";

import { $api } from "@/api/client";
import { Button } from "@/components/ui/button";
import { audioPlayer } from "@/features/audio/audio-player";
import { prefetchAudio } from "@/features/audio/prefetch";
import { type AutoplayMode, useAutoplay } from "@/features/audio/useAutoplay";

import { CardBack } from "./CardBack";
import { CardFront } from "./CardFront";
import { CardMenu } from "./CardMenu";
import { GradeButtons } from "./GradeButtons";
import { GradeHelp } from "./GradeHelp";
import { ListeningFront } from "./exercises/ListeningFront";
import { MultipleChoiceFront } from "./exercises/MultipleChoiceFront";
import { SwitchButton } from "./exercises/SwitchButton";
import { NON_RECOGNITION_NOTICE, REVEAL_ERROR_MESSAGE, SAVE_ERROR_MESSAGE } from "./labels";
import { SessionSummary } from "./SessionSummary";
import { useReviewHotkeys } from "./useReviewHotkeys";
import type { ReviewCard } from "./session-query";
import { useReviewSession } from "./useReviewSession";

function frontAudios(card: ReviewCard | null) {
  const exercise = card?.exercise;
  if (exercise?.type === "recognition" || exercise?.type === "multiple_choice") {
    return { term: exercise.term.audio, front: exercise.front?.audio };
  }
  if (exercise?.type === "listening") return { term: undefined, front: exercise.front_audio };
  return { term: undefined, front: undefined };
}

function autoplayMode(card: ReviewCard | null, switched: boolean): AutoplayMode {
  if (card?.exercise.type === "listening") return "front_only";
  if (card?.exercise.type === "gap") return "none";
  return switched ? "none" : "term_and_front";
}

export function ReviewSession({ extend }: { extend: boolean }) {
  const {
    session,
    card,
    cardKey,
    answered,
    switched,
    recognition,
    exerciseReveal,
    chosenIndex,
    revealFailed,
    reveal,
    choose,
    switchToRecognition,
    submit,
    submitting,
    saveFailed,
    canUndo,
    undo,
    suspend,
  } = useReviewSession(extend);

  const exercise = card?.exercise;
  const canSpaceReveal = recognition !== null || exercise?.type === "listening";
  const suggested = exerciseReveal?.suggested_rating ?? null;
  useReviewHotkeys({
    answered,
    onReveal: canSpaceReveal ? reveal : null,
    suggested,
    onGrade: submit,
  });

  const settings = $api.useQuery("get", "/api/v1/settings");
  useAutoplay({
    cardKey,
    revealed: answered,
    mode: autoplayMode(card, switched),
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

  const errorMessage = (saveFailed || revealFailed) && (
    <p role="alert" className="text-destructive text-sm">
      {saveFailed ? SAVE_ERROR_MESSAGE : REVEAL_ERROR_MESSAGE}
    </p>
  );

  function content() {
    if (!card || !exercise) return null;
    if (recognition) {
      return answered ? (
        <>
          <CardFront term={recognition.term} front={recognition.front} />
          <CardBack
            term={recognition.term}
            back={recognition.back}
            leech={recognition.leech}
            busy={submitting}
            onSuspend={suspend}
          />
        </>
      ) : (
        <>
          <CardFront term={recognition.term} front={recognition.front} onReveal={reveal} />
          {switched && <p className="text-muted-foreground text-sm">Reconhecimento</p>}
        </>
      );
    }
    if (exercise.type === "multiple_choice") {
      return (
        <>
          <MultipleChoiceFront
            exercise={exercise}
            chosenIndex={chosenIndex}
            correctIndex={exerciseReveal?.correct_index ?? null}
            disabled={submitting}
            onChoose={choose}
            onSwitch={switchToRecognition}
          />
          {answered && exerciseReveal && (
            <CardBack
              term={exerciseReveal.term}
              back={exerciseReveal.back}
              leech={card.leech}
              busy={submitting}
              onSuspend={suspend}
            />
          )}
        </>
      );
    }
    if (exercise.type === "listening") {
      if (!answered || !exerciseReveal) {
        return (
          <ListeningFront
            exercise={exercise}
            disabled={submitting}
            onReveal={reveal}
            onSwitch={switchToRecognition}
          />
        );
      }
      return (
        <>
          <CardFront term={exerciseReveal.term} front={exerciseReveal.front} />
          <CardBack
            term={exerciseReveal.term}
            back={exerciseReveal.back}
            leech={card.leech}
            busy={submitting}
            onSuspend={suspend}
          />
        </>
      );
    }
    return (
      <>
        <p role="status" className="text-muted-foreground">
          {NON_RECOGNITION_NOTICE}
        </p>
        <SwitchButton disabled={submitting} onSwitch={switchToRecognition} />
      </>
    );
  }

  return (
    <section className="space-y-6">
      <div className="flex min-h-9 items-center justify-between gap-2">
        <div>{undoButton}</div>
        <CardMenu disabled={submitting} onSuspend={suspend} />
      </div>
      {content()}
      {errorMessage}
      {answered && (
        <GradeButtons
          intervals={card.intervals}
          disabled={submitting}
          suggested={suggested}
          onGrade={submit}
        />
      )}
      <GradeHelp />
    </section>
  );
}
