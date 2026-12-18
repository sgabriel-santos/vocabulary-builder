import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { CardFront } from "../CardFront";
import { MC_QUESTION } from "../labels";
import type { MultipleChoiceExercise } from "../session-query";
import { SwitchButton } from "./SwitchButton";

interface MultipleChoiceFrontProps {
  exercise: MultipleChoiceExercise;
  /** Opção tocada (a resposta ainda pode estar a caminho). */
  chosenIndex: number | null;
  /** Só depois do `reveal`. */
  correctIndex: number | null;
  disabled: boolean;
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
  disabled,
  onChoose,
  onSwitch,
}: MultipleChoiceFrontProps) {
  const answered = correctIndex !== null;
  return (
    <div className="space-y-4">
      <CardFront term={exercise.term} front={exercise.front} />
      <p className="text-muted-foreground text-sm">{MC_QUESTION}</p>
      <div className="grid gap-2">
        {exercise.options.map((option, index) => {
          const state = optionState(index, chosenIndex, correctIndex);
          return (
            <Button
              key={`${String(index)}:${option}`}
              variant="outline"
              disabled={disabled || answered}
              data-result={state ?? undefined}
              className={cn(
                "h-auto justify-start px-4 py-3 text-left whitespace-normal",
                state === "correct" &&
                  "border-green-600 bg-green-100 text-green-900 disabled:opacity-100 dark:bg-green-900/40 dark:text-green-100",
                state === "wrong" &&
                  "border-red-600 bg-red-100 text-red-900 disabled:opacity-100 dark:bg-red-900/40 dark:text-red-100",
              )}
              onClick={() => {
                onChoose(index);
              }}
            >
              {option}
            </Button>
          );
        })}
      </div>
      {!answered && <SwitchButton disabled={disabled} onSwitch={onSwitch} />}
    </div>
  );
}
