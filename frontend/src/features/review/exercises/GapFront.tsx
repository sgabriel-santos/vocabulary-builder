import { LightbulbIcon } from "lucide-react";
import { Fragment, type SubmitEvent, useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

import { ActionBand } from "../ActionBand";
import { Kbd } from "../Kbd";
import { GAP_HINT, GAP_SUBMIT, GAP_TITLE } from "../labels";
import { splitHighlight } from "../highlight";
import type { GapExercise } from "../session-query";
import { SwitchButton } from "./SwitchButton";

const PART_MAX = 100;

interface GapFrontProps {
  exercise: GapExercise;
  language: string | undefined;
  /** Máscaras da dica (`g___`), uma por parte, depois de pedida. */
  hints: string[] | null;
  disabled: boolean;
  onHint: () => void;
  onSubmit: (parts: string[]) => void;
  onSwitch: () => void;
}

export function GapTranslation({ exercise }: { exercise: GapExercise }) {
  const parts = splitHighlight(exercise.translation_pt, exercise.translation_highlight);
  if (!parts) return <p className="text-muted-foreground">{exercise.translation_pt}</p>;
  return (
    <p className="text-muted-foreground">
      {parts.before}
      <mark className="bg-highlight rounded px-0.5 text-inherit">{parts.match}</mark>
      {parts.after}
    </p>
  );
}

/** Frase com 1 a 3 campos inline; Enter passa de campo e, no último, envia (critério 12). */
export function GapFront({
  exercise,
  language,
  hints,
  disabled,
  onHint,
  onSubmit,
  onSwitch,
}: GapFrontProps) {
  const [values, setValues] = useState<string[]>(() =>
    Array.from({ length: exercise.blank_count }, () => ""),
  );
  const inputs = useRef<(HTMLInputElement | null)[]>([]);

  useEffect(() => {
    inputs.current[0]?.focus();
  }, []);

  function submit() {
    if (!disabled) onSubmit(values.map((value) => value.trim()));
  }

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    submit();
  }

  return (
    <div className="space-y-4">
      <form onSubmit={handleSubmit} noValidate>
        <div className="bg-card space-y-4 rounded-xl border p-5 lg:px-10 lg:py-9">
          <p className="text-muted-foreground text-[0.8125rem] font-bold tracking-wider uppercase">
            {GAP_TITLE}
          </p>
          <p className="text-lg leading-10 lg:text-[1.4375rem] lg:leading-[2]">
            {exercise.segments.map((segment, position) => {
              if (segment.blank === null) {
                return <Fragment key={position}>{segment.text}</Fragment>;
              }
              const blank = segment.blank;
              const last = blank === exercise.blank_count - 1;
              const mask = hints?.[blank];
              return (
                <Fragment key={position}>
                  <Input
                    ref={(element) => {
                      inputs.current[blank] = element;
                    }}
                    value={values[blank] ?? ""}
                    aria-label={`Lacuna ${String(blank + 1)}`}
                    aria-describedby={mask ? `gap-hint-${String(blank)}` : undefined}
                    lang={language}
                    maxLength={PART_MAX}
                    // readOnly, não disabled: o campo desabilitado perde o foco durante a dica.
                    readOnly={disabled}
                    autoCapitalize="off"
                    autoCorrect="off"
                    autoComplete="off"
                    spellCheck={false}
                    enterKeyHint={last ? "send" : "next"}
                    className="border-primary mx-1 inline-block h-10 w-36 border-2 align-middle text-[1.0625rem] lg:h-11.5 lg:w-40 lg:text-xl"
                    onChange={(event) => {
                      const next = [...values];
                      next[blank] = event.target.value;
                      setValues(next);
                    }}
                    onKeyDown={(event) => {
                      if (event.key !== "Enter") return;
                      // Safari envia o Enter que confirma a composição com isComposing false.
                      // eslint-disable-next-line @typescript-eslint/no-deprecated
                      if (event.nativeEvent.isComposing || event.keyCode === 229) return;
                      event.preventDefault();
                      if (last) submit();
                      else inputs.current[blank + 1]?.focus();
                    }}
                  />
                  {mask && (
                    <span
                      id={`gap-hint-${String(blank)}`}
                      className="text-muted-foreground mr-1 font-mono text-sm"
                    >
                      {mask}
                    </span>
                  )}
                </Fragment>
              );
            })}
          </p>
          <div className="border-t pt-3">
            <GapTranslation exercise={exercise} />
          </div>
        </div>
        <ActionBand>
          <Button
            type="button"
            variant="outline"
            size="lg"
            className="h-full flex-1"
            disabled={disabled || hints !== null}
            onClick={onHint}
          >
            <LightbulbIcon aria-hidden="true" />
            {GAP_HINT}
          </Button>
          <Button type="submit" size="lg" className="h-full flex-2" disabled={disabled}>
            {GAP_SUBMIT}
            <Kbd>Enter</Kbd>
          </Button>
        </ActionBand>
      </form>
      <SwitchButton disabled={disabled} onSwitch={onSwitch} />
    </div>
  );
}
