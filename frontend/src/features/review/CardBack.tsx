import { Link } from "@tanstack/react-router";
import { ChevronRightIcon } from "lucide-react";

import type { components } from "@/api/schema";
import { SentenceAudio } from "@/features/audio/SentenceAudio";
import {
  PRONUNCIATION_SHORT_LABELS,
  SPEECH_FORM_LABELS,
  SPEECH_FORM_LEVELS,
  SPEECH_LEVEL_LABELS,
} from "@/features/languages/languages";
import { useIsDesktop } from "@/lib/useIsDesktop";
import { cn } from "@/lib/utils";

import { REPROCESS_HINT } from "./labels";
import { LeechNotice } from "./LeechNotice";
import type { RecognitionCard } from "./session-query";

type BackSense = components["schemas"]["BackSense"];

function Sense({
  sense,
  highlighted = false,
  sentenceTranslation,
}: {
  sense: BackSense;
  highlighted?: boolean;
  /** Tradução da frase da frente, no mesmo bloco do sentido dela. */
  sentenceTranslation?: string | null;
}) {
  return (
    <div
      className={cn(
        "space-y-1.5 rounded-xl p-4",
        highlighted ? "bg-secondary lg:space-y-2.5 lg:px-7 lg:py-6.5" : "bg-card border",
      )}
    >
      <p
        className={cn(
          "text-xs font-bold tracking-[0.06em] uppercase lg:text-[0.8125rem]",
          highlighted ? "text-primary" : "text-muted-foreground",
        )}
      >
        {sense.part_of_speech}
        {highlighted && " · sentido da frase"}
      </p>
      {highlighted && (
        <p className="font-heading text-[1.375rem] leading-tight font-bold lg:text-3xl">
          {sense.translation_pt}
        </p>
      )}
      <p className={cn("text-[0.9375rem] leading-normal", highlighted && "lg:text-[1.0625rem]")}>
        {sense.definition}
      </p>
      {sentenceTranslation && (
        <p className="text-muted-foreground text-sm lg:text-[0.9375rem]">{sentenceTranslation}</p>
      )}
      {!highlighted && <p className="text-muted-foreground text-sm">{sense.translation_pt}</p>}
      {sense.example && (
        <div className="flex items-start gap-3 pt-1">
          <p className="min-w-0 flex-1 text-sm italic">
            {sense.example.text}
            {sense.example.translation_pt && (
              <span className="text-muted-foreground block not-italic">
                {sense.example.translation_pt}
              </span>
            )}
          </p>
          <SentenceAudio audio={sense.example.audio} label={sense.example.text} />
        </div>
      )}
    </div>
  );
}

/** Verso na ordem do RF-006; os sentidos já vêm com o da frase primeiro (RN-002). */
interface CardBackProps {
  term: RecognitionCard["term"];
  back: RecognitionCard["back"];
  leech: RecognitionCard["leech"];
  busy: boolean;
  onSuspend: () => void;
}

export function CardBack({ term, back, leech, busy, onSuspend }: CardBackProps) {
  const hasHighlight = back.highlighted_sense !== null && back.senses.length > 0;
  const [first, ...rest] = back.senses;
  const others = hasHighlight ? rest : back.senses;
  const isDesktop = useIsDesktop();
  const detailLink = (
    <Link
      to="/terms/$termId"
      params={{ termId: term.id }}
      className={cn(
        "focus-visible:ring-ring/50 flex items-center text-[0.9375rem] outline-none focus-visible:ring-3",
        isDesktop
          ? "text-primary ml-auto min-h-11 gap-1.5 rounded-lg font-bold"
          : "bg-card min-h-13 justify-between gap-2 rounded-xl border px-4 font-semibold",
      )}
    >
      Ver termo completo
      <ChevronRightIcon
        aria-hidden="true"
        className={isDesktop ? "size-4.5" : "text-muted-foreground size-5"}
      />
    </Link>
  );

  return (
    <div className="space-y-3 lg:space-y-4.5">
      {hasHighlight && first && (
        <Sense sense={first} highlighted sentenceTranslation={back.sentence_translation} />
      )}
      <div className="flex flex-wrap items-center justify-between gap-3 empty:hidden">
        {(Boolean(term.pronunciation) || term.speech_level !== null) && (
          <p className="flex flex-wrap items-center gap-2 text-sm lg:text-[0.9375rem]">
            {term.pronunciation && (
              <span>
                <span className="text-muted-foreground">
                  {PRONUNCIATION_SHORT_LABELS[term.language]}
                </span>{" "}
                <span className="font-ipa ml-1 text-[0.9375rem] lg:text-base">
                  {term.pronunciation}
                </span>
              </span>
            )}
            {term.speech_level && (
              <span className="text-muted-foreground">
                {SPEECH_LEVEL_LABELS[term.speech_level]}
              </span>
            )}
          </p>
        )}
        {isDesktop && detailLink}
      </div>
      {term.speech_forms && (
        <p className="flex flex-wrap gap-x-3 gap-y-1 text-sm" aria-label="Formas por nível de fala">
          {SPEECH_FORM_LEVELS.map((level) => (
            <span key={level}>
              <span className="text-muted-foreground">{SPEECH_FORM_LABELS[level]}: </span>
              {term.speech_forms?.[level]}
            </span>
          ))}
        </p>
      )}
      {!hasHighlight && back.sentence_translation && (
        <p className="text-muted-foreground">{back.sentence_translation}</p>
      )}
      {back.reprocess_hint && (
        <p className="text-muted-foreground rounded-xl border border-dashed p-3 text-sm">
          {REPROCESS_HINT}
        </p>
      )}
      {others.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-sm font-bold">
            {hasHighlight ? `Outros sentidos de ${term.text}` : `Sentidos de ${term.text}`}
          </h2>
          {others.map((sense) => (
            <Sense key={sense.index} sense={sense} />
          ))}
        </section>
      )}
      {leech && (
        <LeechNotice termId={term.id} lapses={leech.lapses} disabled={busy} onSuspend={onSuspend} />
      )}
      {!isDesktop && detailLink}
    </div>
  );
}
