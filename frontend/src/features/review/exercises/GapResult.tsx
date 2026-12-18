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
  correct: "border-green-600 bg-green-100 text-green-900 dark:bg-green-900/40 dark:text-green-100",
  close:
    "border-yellow-600 bg-yellow-100 text-yellow-900 dark:bg-yellow-900/40 dark:text-yellow-100",
  wrong: "border-red-600 bg-red-100 text-red-900 dark:bg-red-900/40 dark:text-red-100",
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
  return (
    <div className="bg-card space-y-4 rounded-xl border p-6">
      <div className="flex items-start gap-2">
        <p className="text-lg leading-10">
          {exercise.segments.map((segment, position) => {
            if (segment.blank === null) return segment.text;
            const given = parts[segment.blank] ?? "";
            const state = partState(given, expected[segment.blank] ?? "", result, language);
            return (
              <span
                key={position}
                data-result={state}
                className={cn("mx-1 inline-block rounded border px-2", STATE_CLASS[state])}
              >
                {given === "" ? "—" : given}
              </span>
            );
          })}
        </p>
        {reveal.gap_audio && <SentenceAudio audio={reveal.gap_audio} label="a frase" />}
      </div>
      <GapTranslation exercise={exercise} />
      <p role="status" className="font-medium">
        <Message result={result} expected={expected} />
      </p>
    </div>
  );
}
