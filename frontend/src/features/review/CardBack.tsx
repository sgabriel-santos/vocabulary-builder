import { Link } from "@tanstack/react-router";

import type { components } from "@/api/schema";
import { SentenceAudio } from "@/features/audio/SentenceAudio";
import {
  PRONUNCIATION_LABELS,
  SPEECH_FORM_LABELS,
  SPEECH_FORM_LEVELS,
  SPEECH_LEVEL_LABELS,
} from "@/features/languages/languages";
import { cn } from "@/lib/utils";

import { REPROCESS_HINT } from "./labels";
import { LeechNotice } from "./LeechNotice";
import type { RecognitionCard } from "./session-query";

type BackSense = components["schemas"]["BackSense"];

function Sense({ sense, highlighted = false }: { sense: BackSense; highlighted?: boolean }) {
  return (
    <div className={cn("space-y-1", highlighted && "bg-primary/5 rounded-lg border p-4")}>
      <p className="text-muted-foreground text-xs">{sense.part_of_speech}</p>
      <p className={cn(highlighted && "text-lg font-medium")}>{sense.definition}</p>
      <p className="text-muted-foreground">{sense.translation_pt}</p>
      {sense.example && (
        <div className="flex items-start gap-2 pt-1">
          <p className="text-sm italic">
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

  return (
    <div className="space-y-4">
      {hasHighlight && first && <Sense sense={first} highlighted />}
      {(Boolean(term.pronunciation) || term.speech_level !== null) && (
        <p className="flex flex-wrap items-center gap-2 text-sm">
          {term.pronunciation && (
            <span>
              <span className="text-muted-foreground">{PRONUNCIATION_LABELS[term.language]}: </span>
              <span className="font-mono">{term.pronunciation}</span>
            </span>
          )}
          {term.speech_level && (
            <span className="text-muted-foreground">{SPEECH_LEVEL_LABELS[term.speech_level]}</span>
          )}
        </p>
      )}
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
      {back.sentence_translation && (
        <p className="text-muted-foreground">{back.sentence_translation}</p>
      )}
      {back.reprocess_hint && (
        <p className="text-muted-foreground rounded-md border border-dashed p-3 text-sm">
          {REPROCESS_HINT}
        </p>
      )}
      {others.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-sm font-medium">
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
      <Link
        to="/terms/$termId"
        params={{ termId: term.id }}
        className="text-primary inline-block text-sm underline-offset-4 hover:underline"
      >
        Ver detalhe do termo
      </Link>
    </div>
  );
}
