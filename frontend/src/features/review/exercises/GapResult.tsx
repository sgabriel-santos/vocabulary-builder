import { CheckIcon, TriangleAlertIcon, XIcon } from "lucide-react";

import type { components } from "@/api/schema";
import { SentenceAudio } from "@/features/audio/SentenceAudio";
import { cn } from "@/lib/utils";

import { expectedLabel, GAP_CLOSE_FORM, GAP_CLOSE_TYPO, GAP_CORRECT, GAP_WRONG } from "../labels";
import type { ExerciseReveal, GapExercise } from "../session-query";
import { GapTranslation } from "./GapFront";

type GapResultValue = components["schemas"]["GapResult"];
type PartState = "correct" | "close" | "wrong";

/** Espelha `normalize_answer` do servidor (aspas, pontuação, espaços; sem espaços no coreano). */
function normalize(text: string, language: string | undefined) {
  const folded = text
    .normalize("NFC")
    .replace(/[\u2018\u2019\u02bc]/g, "'")
    .replace(/[\u201c\u201d]/g, '"')
    .toLowerCase()
    .replace(/\p{P}/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
  return language === "ko" ? folded.replace(/ /g, "") : folded;
}

function partState(
  given: string,
  expected: string,
  result: GapResultValue,
  language: string | undefined,
): PartState {
  if (result === "correct") return "correct";
  if (normalize(given, language) === normalize(expected, language)) return "correct";
  return result === "wrong" ? "wrong" : "close";
}

function Message({ result, expected }: { result: GapResultValue; expected: string[] }) {
  const em = <em>{expectedLabel(expected)}</em>;
  if (result === "correct") return <>{GAP_CORRECT}</>;
  if (result === "close_form")
    return (
      <>
        {GAP_CLOSE_FORM} {em}
      </>
    );
  if (result === "close_typo")
    return (
      <>
        {GAP_CLOSE_TYPO} {em}
      </>
    );
  return (
    <>
      {GAP_WRONG} {em}
    </>
  );
}

const STATE_CLASS: Record<PartState, string> = {
  correct: "border-success bg-success-soft text-success-text",
  close: "border-warning bg-warning-soft text-warning-text",
  wrong: "border-danger bg-danger-soft text-danger-text",
};

const STATE_ICON = { correct: CheckIcon, close: TriangleAlertIcon, wrong: XIcon };

const RESULT_STATE: Record<GapResultValue, PartState> = {
  correct: "correct",
  close_form: "correct",
  close_typo: "close",
  wrong: "wrong",
};

interface GapResultProps {
  exercise: GapExercise;
  reveal: ExerciseReveal;
  /** O que o usuário digitou, uma entrada por lacuna. */
  parts: string[];
  language: string | undefined;
}

/** Frase com cada parte marcada, a mensagem do resultado e o áudio da frase completa (RF-011). */
export function GapResult({ exercise, reveal, parts, language }: GapResultProps) {
  const result = reveal.result ?? "wrong";
  const expected = reveal.expected_parts ?? [];
  const overall = RESULT_STATE[result];
  const OverallIcon = STATE_ICON[overall];
  return (
    <div className="bg-card space-y-3.5 rounded-xl border p-5 lg:space-y-5 lg:px-10 lg:py-9">
      <div className="flex items-start gap-2">
        <p className="text-lg leading-10 lg:text-[1.4375rem] lg:leading-[2]">
          {exercise.segments.map((segment, position) => {
            if (segment.blank === null) return segment.text;
            const given = parts[segment.blank] ?? "";
            const state = partState(given, expected[segment.blank] ?? "", result, language);
            const Icon = STATE_ICON[state];
            return (
              <span
                key={position}
                data-result={state}
                className={cn(
                  "mx-1 inline-flex items-center gap-1 rounded-[10px] border-2 px-2 align-middle leading-8",
                  STATE_CLASS[state],
                )}
              >
                <Icon aria-hidden="true" className="size-4" />
                {given === "" ? "—" : given}
              </span>
            );
          })}
        </p>
        {reveal.gap_audio && <SentenceAudio audio={reveal.gap_audio} label="a frase" />}
      </div>
      <GapTranslation exercise={exercise} />
      <p
        role="status"
        className={cn(
          "flex items-center gap-2 font-bold",
          overall === "correct" && "text-success-text",
          overall === "close" && "text-warning-text",
          overall === "wrong" && "text-danger-text",
        )}
      >
        <OverallIcon aria-hidden="true" className="size-5 shrink-0" />
        <span>
          <Message result={result} expected={expected} />
        </span>
      </p>
    </div>
  );
}
