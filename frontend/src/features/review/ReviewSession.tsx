import { RefreshCw, Undo2Icon } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { $api } from "@/api/client";
import { ConnectionNotice } from "@/components/feedback/ConnectionNotice";
import { ErrorState } from "@/components/feedback/ErrorState";
import { CardSkeleton } from "@/components/feedback/skeletons";
import { NavFrame } from "@/components/layout/NavFrame";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { audioPlayer } from "@/features/audio/audio-player";
import { prefetchAudio } from "@/features/audio/prefetch";
import {
  type AutoplayMode,
  useAutoplay,
  useAutoplayAfterAnswer,
} from "@/features/audio/useAutoplay";

import { ActionBand } from "./ActionBand";
import { CardBack } from "./CardBack";
import { CardFront } from "./CardFront";
import { CardMenu } from "./CardMenu";
import { FocusFrame, type FocusProgress } from "./FocusFrame";
import { GradeButtons } from "./GradeButtons";
import { GradeHelp } from "./GradeHelp";
import { languagesQueryOptions } from "@/features/languages/useLanguages";
import { GapFront } from "./exercises/GapFront";
import { GapResult } from "./exercises/GapResult";
import { ListeningFront } from "./exercises/ListeningFront";
import { MultipleChoiceFront } from "./exercises/MultipleChoiceFront";
import { Kbd } from "./Kbd";
import {
  CARD_KEPT,
  CHOICE_KEPT,
  GRADE_HELP_TITLE,
  RETRY,
  retryText,
  REVEAL_ANSWER,
} from "./labels";
import { ReviewEmptyState } from "./ReviewEmptyState";
import { SessionSummary } from "./SessionSummary";
import { SlowNotice } from "./SlowNotice";
import { useReviewHotkeys } from "./useReviewHotkeys";
import type { ReviewCard } from "./session-query";
import { cn } from "@/lib/utils";
import { useReviewSession } from "./useReviewSession";
import { useReviewSounds } from "./useReviewSounds";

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
  const settings = $api.useQuery("get", "/api/v1/settings");
  // Desligado até as configurações carregarem: quem desativou não ouve nem o primeiro som.
  const sounds = useReviewSounds(settings.data?.sound_effects === true);
  const {
    session,
    card,
    cardKey,
    answered,
    switched,
    recognition,
    exerciseReveal,
    chosenIndex,
    actionFailure,
    retry,
    reveal,
    choose,
    switchToRecognition,
    requestHint,
    submitGap,
    hints,
    gapParts,
    submit,
    submitting,
    checking,
    savingRating,
    saveFailure,
    canUndo,
    undo,
    suspend,
    graded,
  } = useReviewSession(extend, sounds);
  const [menuOpen, setMenuOpen] = useState(false);
  // Comemorada uma vez por visita: desfazer e terminar de novo não repete, nem os extras.
  const [goalState, setGoalState] = useState<"idle" | "open" | "celebrated">("idle");
  if (goalState === "idle" && (session.data?.summary.goal.remaining ?? 0) > 0) {
    setGoalState("open");
  }
  const [helpOpen, setHelpOpen] = useState(false);

  const exercise = card?.exercise;
  const canSpaceReveal = recognition !== null || exercise?.type === "listening";
  const suggested = exerciseReveal?.suggested_rating ?? null;
  useReviewHotkeys({
    answered,
    onReveal: canSpaceReveal ? reveal : null,
    suggested,
    onGrade: submit,
    enabled: !menuOpen && !helpOpen,
  });

  useAutoplay({
    cardKey,
    revealed: answered,
    mode: autoplayMode(card, switched),
    term: frontAudios(card).term,
    front: frontAudios(card).front,
    settings: settings.data,
  });
  useAutoplayAfterAnswer({
    cardKey,
    answered: answered && exercise?.type === "gap" && !switched,
    audio: exerciseReveal?.gap_audio,
    settings: settings.data,
  });
  const languages = useQuery(languagesQueryOptions());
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
    return (
      <FocusFrame progress={null}>
        <CardSkeleton />
      </FocusFrame>
    );
  }
  if (session.isError) {
    return (
      <NavFrame>
        <ErrorState
          what="a revisão"
          onRetry={() => {
            void session.refetch();
          }}
        />
      </NavFrame>
    );
  }

  const { summary } = session.data;
  // Sem cartão logo ao abrir não há sessão em foco: a navegação continua à mão.
  if (!card && !graded) {
    return (
      <NavFrame>
        <ReviewEmptyState summary={summary} />
      </NavFrame>
    );
  }

  const { goal } = summary;
  const progress: FocusProgress =
    extend || (card && goal.remaining === 0)
      ? { kind: "extras", remaining: goal.beyond }
      : { kind: "goal", done: goal.done, total: goal.total };

  const undoButton = canUndo && (
    <Button
      variant="ghost"
      size="icon"
      aria-label="Desfazer"
      title="Desfazer"
      disabled={submitting}
      onClick={undo}
    >
      <Undo2Icon aria-hidden="true" className="text-muted-foreground size-5 lg:size-5.5" />
    </Button>
  );

  if (!card) {
    return (
      <FocusFrame progress={null} actions={undoButton} finished>
        <SessionSummary
          summary={summary}
          busy={submitting}
          celebrate={goalState === "open" && summary.goal.remaining === 0}
          onShown={(celebrated) => {
            sounds.ended(celebrated);
            if (celebrated) setGoalState("celebrated");
          }}
        />
      </FocusFrame>
    );
  }

  function content() {
    if (!card || !exercise) return null;
    if (recognition) {
      return answered ? (
        <>
          <CardFront
            term={recognition.term}
            front={recognition.front}
            translation={recognition.back.sentence_translation}
          />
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
          {switched && <p className="text-muted-foreground text-center text-sm">Reconhecimento</p>}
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
            translation={exerciseReveal?.back.sentence_translation ?? null}
            disabled={submitting}
            checking={checking}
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
            onSwitch={switchToRecognition}
          />
        );
      }
      return (
        <>
          <CardFront
            term={exerciseReveal.term}
            front={exerciseReveal.front}
            translation={exerciseReveal.back.sentence_translation}
          />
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
    if (exercise.type !== "gap") return null;
    if (!answered || !exerciseReveal) {
      return (
        <GapFront
          key={cardKey}
          exercise={exercise}
          language={languages.data?.active}
          hints={hints}
          disabled={submitting}
          failure={actionFailure}
          onHint={requestHint}
          onSubmit={submitGap}
          onSwitch={switchToRecognition}
        />
      );
    }
    return (
      <>
        <GapResult
          exercise={exercise}
          reveal={exerciseReveal}
          parts={gapParts ?? []}
          language={languages.data?.active}
        />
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

  // Na frente da lacuna, a faixa (Dica e Enviar) é do próprio formulário.
  const gapFront = !recognition && exercise?.type === "gap" && !answered;

  return (
    <FocusFrame
      progress={progress}
      actions={
        <>
          {undoButton}
          <CardMenu
            open={menuOpen}
            onOpenChange={setMenuOpen}
            disabled={submitting}
            onHelp={() => {
              setHelpOpen(true);
            }}
            onSuspend={suspend}
          />
        </>
      }
    >
      {/* A chave remonta o cartão novo e repete a entrada. A lacuna anima só a frase, no GapFront:
          o transform aqui tiraria do lugar a faixa fixa que fica dentro do formulário. */}
      <section
        key={cardKey}
        className={cn(
          "space-y-3 lg:space-y-4.5",
          exercise?.type !== "gap" && "motion-safe:animate-card-enter",
        )}
      >
        {content()}
        {/* Na múltipla escolha, o aviso fica junto das opções. */}
        {checking && (recognition !== null || exercise?.type !== "multiple_choice") && (
          <SlowNotice />
        )}
      </section>
      {answered ? (
        <GradeButtons
          intervals={card.intervals}
          disabled={submitting}
          suggested={suggested}
          saving={savingRating}
          failure={saveFailure}
          onGrade={submit}
        />
      ) : (
        !gapFront && (
          <ActionBand
            beside
            className={actionFailure ? "h-13" : undefined}
            notice={
              actionFailure && (
                <ConnectionNotice
                  offline={actionFailure.offline}
                  text={retryText(
                    actionFailure.offline,
                    actionFailure.action.kind === "choice" ? CHOICE_KEPT : CARD_KEPT,
                  )}
                />
              )
            }
          >
            {actionFailure ? (
              <Button size="lg" className="w-full lg:h-full" disabled={submitting} onClick={retry}>
                <RefreshCw aria-hidden="true" />
                {RETRY}
              </Button>
            ) : (
              canSpaceReveal && (
                <Button
                  size="lg"
                  className="w-full self-center"
                  disabled={submitting}
                  onClick={reveal}
                >
                  {REVEAL_ANSWER}
                  <Kbd>Espaço</Kbd>
                </Button>
              )
            )}
          </ActionBand>
        )
      )}
      <Dialog open={helpOpen} onOpenChange={setHelpOpen}>
        <DialogContent showCloseButton={false}>
          <DialogHeader>
            <DialogTitle>{GRADE_HELP_TITLE}</DialogTitle>
          </DialogHeader>
          <GradeHelp />
          <DialogFooter showCloseButton />
        </DialogContent>
      </Dialog>
    </FocusFrame>
  );
}
