import { LightbulbIcon, RefreshCw } from "lucide-react";
import { Fragment, type SubmitEvent, useEffect, useRef, useState } from "react";

import { ConnectionNotice } from "@/components/feedback/ConnectionNotice";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

import { ActionBand } from "../ActionBand";
import { Kbd } from "../Kbd";
import { CARD_KEPT, GAP_HINT, GAP_SUBMIT, GAP_TITLE, RETRY, retryText, TEXT_KEPT } from "../labels";
import { splitHighlight } from "../highlight";
import type { GapExercise } from "../session-query";
import { SwitchButton } from "./SwitchButton";
import type { ActionFailure } from "./useExerciseActions";

const PART_MAX = 100;

interface GapFrontProps {
  exercise: GapExercise;
  language: string | undefined;
  /** Máscaras da dica (`g___`), uma por parte, depois de pedida. */
  hints: string[] | null;
  disabled: boolean;
  failure: ActionFailure | null;
  onHint: () => void;
  onSubmit: (parts: string[]) => void;
  onSwitch: () => void;
}

export function GapTranslation({ exercise }: { exercise: GapExercise }) {
  const parts = splitHighlight(exercise.translation_pt, exercise.translation_highlight);
  const className = "text-muted-foreground text-[0.9375rem] leading-normal lg:text-[1.0625rem]";
  if (!parts) return <p className={className}>{exercise.translation_pt}</p>;
  return (
    <p className={className}>
      {parts.before}
      <mark className="bg-highlight rounded-[4px] px-[3px] text-inherit">{parts.match}</mark>
      {parts.after}
    </p>
  );
}

function letters(mask: string): string {
  const count = mask.replace(/\s/g, "").length;
  return `${String(count)} ${count === 1 ? "letra" : "letras"}`;
}

/** Frase com 1 a 3 campos inline; Enter passa de campo e, no último, envia (critério 12). */
export function GapFront({
  exercise,
  language,
  hints,
  disabled,
  failure,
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

  const written = values.some((value) => value.trim() !== "");
  const submitFailed = failure?.action.kind === "gap";

  function submit() {
    if (!disabled) onSubmit(values.map((value) => value.trim()));
  }

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    submit();
  }

  return (
    <div className="space-y-3.5 lg:space-y-4.5">
      <form onSubmit={handleSubmit} noValidate>
        <div className="bg-card motion-safe:animate-card-enter space-y-3.5 rounded-xl border p-5 lg:space-y-5 lg:px-10 lg:py-9">
          <p className="text-muted-foreground text-[0.8125rem] font-bold tracking-[0.06em] uppercase">
            {GAP_TITLE}
          </p>
          <p className="text-lg leading-10 lg:text-[1.4375rem] lg:leading-[2]">
            {exercise.segments.map((segment, position) => {
              if (segment.blank === null) {
                return <Fragment key={position}>{segment.text}</Fragment>;
              }
              const blank = segment.blank;
              const last = blank === exercise.blank_count - 1;
              return (
                <Fragment key={position}>
                  <Input
                    ref={(element) => {
                      inputs.current[blank] = element;
                    }}
                    value={values[blank] ?? ""}
                    aria-label={`Lacuna ${String(blank + 1)}`}
                    aria-describedby={hints ? `gap-hint-${String(blank)}` : undefined}
                    lang={language}
                    maxLength={PART_MAX}
                    // readOnly, não disabled: o campo desabilitado perde o foco durante a dica.
                    readOnly={disabled}
                    autoCapitalize="off"
                    autoCorrect="off"
                    autoComplete="off"
                    spellCheck={false}
                    enterKeyHint={last ? "send" : "next"}
                    className="border-primary focus-visible:border-primary focus-visible:ring-secondary inline-block h-9.5 w-30 rounded-[10px] border-2 px-2.5 align-middle text-[1.0625rem] md:text-[1.0625rem] lg:h-11.5 lg:w-40 lg:px-3 lg:text-[1.3125rem]"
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
                </Fragment>
              );
            })}
          </p>
          {hints?.map((mask, blank) => (
            <p
              key={blank}
              id={`gap-hint-${String(blank)}`}
              className="flex flex-wrap items-center gap-2 text-sm lg:gap-2.5 lg:text-[0.9375rem]"
            >
              <span className="text-warning-text inline-flex items-center gap-1 font-bold">
                <LightbulbIcon aria-hidden="true" className="size-4 lg:size-4.5" />
                {hints.length > 1 ? `${GAP_HINT} ${String(blank + 1)}` : GAP_HINT}
              </span>
              <span className="font-mono text-[1.0625rem] tracking-[0.08em] lg:text-xl">
                {mask}
              </span>
              <span className="text-muted-foreground">{letters(mask)}</span>
            </p>
          ))}
          <div className="border-t pt-3 lg:pt-4">
            <GapTranslation exercise={exercise} />
          </div>
        </div>
        <ActionBand
          className={failure ? "h-13" : undefined}
          notice={
            failure && (
              <ConnectionNotice
                offline={failure.offline}
                text={retryText(failure.offline, written ? TEXT_KEPT : CARD_KEPT)}
              />
            )
          }
        >
          <Button
            type="button"
            variant="outline"
            size="lg"
            className="text-muted-foreground flex-1 self-center px-3 disabled:opacity-70"
            disabled={disabled || hints !== null}
            onClick={onHint}
          >
            <LightbulbIcon aria-hidden="true" className="size-4.5" />
            {GAP_HINT}
          </Button>
          <Button type="submit" size="lg" className="flex-2 self-center" disabled={disabled}>
            {submitFailed && <RefreshCw aria-hidden="true" />}
            {submitFailed ? RETRY : GAP_SUBMIT}
            <Kbd>Enter</Kbd>
          </Button>
        </ActionBand>
      </form>
      <SwitchButton disabled={disabled} onSwitch={onSwitch} />
    </div>
  );
}
