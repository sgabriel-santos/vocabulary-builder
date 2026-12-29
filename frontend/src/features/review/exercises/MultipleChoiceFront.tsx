import { CheckIcon, XIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { CardFront } from "../CardFront";
import { GAP_CORRECT, MC_QUESTION, MC_WRONG } from "../labels";
import type { MultipleChoiceExercise } from "../session-query";
import { SlowNotice } from "../SlowNotice";
import { DelayedSpinner } from "../WaitSpinner";
import { SwitchButton } from "./SwitchButton";

interface MultipleChoiceFrontProps {
  exercise: MultipleChoiceExercise;
  /** Opção tocada (a resposta ainda pode estar a caminho). */
  chosenIndex: number | null;
  /** Só depois do `reveal`. */
  correctIndex: number | null;
  /** Tradução da frase; só depois do `reveal`. */
  translation: string | null;
  disabled: boolean;
  /** Resposta enviada, ainda sem retorno do servidor. */
  checking: boolean;
  onChoose: (index: number) => void;
  onSwitch: () => void;
}

function optionState(index: number, chosen: number | null, correct: number | null) {
  if (correct === null) return null;
  if (index === correct) return "correct";
  return index === chosen ? "wrong" : null;
}

export function MultipleChoiceFront({
  exercise,
  chosenIndex,
  correctIndex,
  translation,
  disabled,
  checking,
  onChoose,
  onSwitch,
}: MultipleChoiceFrontProps) {
  const answered = correctIndex !== null;
  return (
    <div className="space-y-3 lg:space-y-4.5">
      <CardFront term={exercise.term} front={exercise.front} translation={translation} />
      {answered ? (
        <p
          role="status"
          className={cn(
            "flex items-center gap-2 text-[0.9375rem] font-bold lg:text-[1.0625rem]",
            chosenIndex === correctIndex ? "text-success-text" : "text-danger-text",
          )}
        >
          {chosenIndex === correctIndex ? (
            <CheckIcon aria-hidden="true" className="size-5" strokeWidth={3} />
          ) : (
            <XIcon aria-hidden="true" className="size-5" strokeWidth={3} />
          )}
          {chosenIndex === correctIndex ? GAP_CORRECT : MC_WRONG}
        </p>
      ) : (
        <p className="text-muted-foreground text-sm">{MC_QUESTION}</p>
      )}
      <div className="grid gap-2 lg:grid-cols-2 lg:gap-3">
        {exercise.options.map((option, index) => {
          const state = optionState(index, chosenIndex, correctIndex);
          // Continua marcada se a conferência falhar (R3).
          const marked = !answered && index === chosenIndex;
          const waiting = marked && checking;
          return (
            <Button
              key={`${String(index)}:${option}`}
              variant="outline"
              disabled={disabled || answered}
              data-result={state ?? undefined}
              data-chosen={marked || undefined}
              data-checking={waiting || undefined}
              className={cn(
                "h-auto min-h-13 justify-between border-2 px-4 py-3 text-left text-base font-semibold whitespace-normal lg:min-h-15 lg:px-5 lg:text-[1.0625rem]",
                answered && "text-muted-foreground disabled:opacity-100",
                marked && "border-primary bg-secondary text-primary-strong disabled:opacity-100",
                state === "correct" && "border-success bg-success-soft text-success-text",
                state === "wrong" &&
                  "border-danger bg-danger-soft text-danger-text motion-safe:animate-option-shake",
              )}
              onClick={() => {
                onChoose(index);
              }}
            >
              {option}
              {waiting && <DelayedSpinner />}
              {state === "correct" && (
                <CheckIcon
                  aria-hidden="true"
                  className="motion-safe:animate-icon-pop size-5"
                  strokeWidth={3}
                />
              )}
              {state === "wrong" && (
                <XIcon
                  aria-hidden="true"
                  className="motion-safe:animate-icon-pop size-5"
                  strokeWidth={3}
                />
              )}
            </Button>
          );
        })}
      </div>
      {checking && !answered && <SlowNotice />}
      {!answered && <SwitchButton disabled={disabled} onSwitch={onSwitch} />}
    </div>
  );
}
