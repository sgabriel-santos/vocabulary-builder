import { Volume2Icon } from "lucide-react";

import { AudioButton } from "@/features/audio/AudioButton";

import { LISTENING_EYEBROW, LISTENING_HELP, LISTENING_TITLE } from "../labels";
import type { ListeningExercise } from "../session-query";
import { SwitchButton } from "./SwitchButton";

interface ListeningFrontProps {
  exercise: ListeningExercise;
  disabled: boolean;
  onSwitch: () => void;
}

/** Só o áudio na frente: nem o termo nem o texto da frase (RF-007). */
export function ListeningFront({ exercise, disabled, onSwitch }: ListeningFrontProps) {
  return (
    <div className="space-y-4">
      <div className="bg-card flex flex-col items-center gap-4 rounded-xl border px-5 py-7 text-center">
        <p className="text-muted-foreground text-[0.8125rem] font-bold tracking-wider uppercase">
          {LISTENING_EYEBROW}
        </p>
        <h2 className="font-heading text-2xl font-bold">{LISTENING_TITLE}</h2>
        <AudioButton
          audio={exercise.front_audio}
          label="a frase"
          variant="term"
          className="bg-primary text-primary-foreground hover:bg-primary-strong size-24 rounded-full shadow-[0_4px_0_var(--primary-strong)]"
        >
          <Volume2Icon aria-hidden="true" className="size-10" />
        </AudioButton>
        <AudioButton
          audio={exercise.front_audio}
          label="a frase"
          variant="term"
          slow
          className="bg-card text-foreground border-border h-11 w-auto rounded-full px-4"
        >
          Ouvir devagar · 0,75×
        </AudioButton>
        <p className="text-muted-foreground text-sm">{LISTENING_HELP}</p>
      </div>
      <SwitchButton disabled={disabled} onSwitch={onSwitch} />
    </div>
  );
}
