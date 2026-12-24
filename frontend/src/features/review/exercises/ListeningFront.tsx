import { PlayIcon } from "lucide-react";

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
    <div className="space-y-4 lg:space-y-4.5">
      <div className="bg-card flex flex-col items-center gap-4.5 rounded-xl border px-5 py-7 text-center lg:gap-5.5 lg:px-10 lg:py-11">
        <p className="text-muted-foreground text-[0.8125rem] font-bold tracking-[0.06em] uppercase">
          {LISTENING_EYEBROW}
        </p>
        <h2 className="font-heading text-2xl leading-tight font-bold lg:text-[2rem]">
          {LISTENING_TITLE}
        </h2>
        <AudioButton
          audio={exercise.front_audio}
          label="a frase"
          variant="term"
          playingIconClassName="size-8 lg:size-9.5"
          className="bg-primary text-primary-foreground hover:bg-primary-strong size-24 rounded-full shadow-[0_4px_0_var(--primary-strong)] lg:size-29"
        >
          <PlayIcon aria-hidden="true" className="size-8 fill-current lg:size-9.5" />
        </AudioButton>
        <AudioButton
          audio={exercise.front_audio}
          label="a frase"
          variant="term"
          slow
          className="bg-card text-foreground border-border hover:bg-muted h-11 w-auto rounded-full px-3.5 text-sm font-semibold lg:px-4.5 lg:text-[0.9375rem]"
        >
          Ouvir devagar · 0,75×
        </AudioButton>
        <p className="text-muted-foreground text-sm lg:text-[0.9375rem]">{LISTENING_HELP}</p>
      </div>
      <SwitchButton disabled={disabled} onSwitch={onSwitch} />
    </div>
  );
}
