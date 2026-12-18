import { Button } from "@/components/ui/button";
import { SentenceAudio } from "@/features/audio/SentenceAudio";

import { LISTENING_REVEAL, LISTENING_REVEAL_HINT, LISTENING_TITLE } from "../labels";
import type { ListeningExercise } from "../session-query";
import { SwitchButton } from "./SwitchButton";

interface ListeningFrontProps {
  exercise: ListeningExercise;
  disabled: boolean;
  onReveal: () => void;
  onSwitch: () => void;
}

/** Só o áudio na frente: nem o termo nem o texto da frase (RF-007). */
export function ListeningFront({ exercise, disabled, onReveal, onSwitch }: ListeningFrontProps) {
  return (
    <div className="space-y-4">
      <div className="bg-card flex min-h-48 flex-col items-center justify-center gap-4 rounded-xl border p-6">
        <h2 className="text-xl font-semibold">{LISTENING_TITLE}</h2>
        <div className="scale-150 py-3">
          <SentenceAudio audio={exercise.front_audio} label="a frase" />
        </div>
        <Button disabled={disabled} onClick={onReveal}>
          {LISTENING_REVEAL}
        </Button>
        <span aria-hidden="true" className="text-muted-foreground text-sm">
          {LISTENING_REVEAL_HINT}
        </span>
      </div>
      <SwitchButton disabled={disabled} onSwitch={onSwitch} />
    </div>
  );
}
