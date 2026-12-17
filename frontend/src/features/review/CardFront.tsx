import { AudioButton } from "@/features/audio/AudioButton";
import { SentenceAudio } from "@/features/audio/SentenceAudio";
import { cn } from "@/lib/utils";

import { splitHighlight } from "./highlight";
import type { RecognitionCard } from "./session-query";

type Term = RecognitionCard["term"];
type Front = RecognitionCard["front"];

function FrontSentence({ front }: { front: NonNullable<Front> }) {
  const parts = splitHighlight(front.text, front.highlight);
  if (!parts) return <p className="text-lg">{front.text}</p>;
  return (
    <p className="text-lg">
      {parts.before}
      <mark className="rounded bg-yellow-200 px-0.5 text-inherit dark:bg-yellow-500/40">
        {parts.match}
      </mark>
      {parts.after}
    </p>
  );
}

interface CardFrontProps {
  term: Term;
  front: Front;
  /** Sem `onReveal`, a frente fica estática (acima do verso). */
  onReveal?: () => void;
}

/**
 * Termo e frase com a forma marcada; sem IPA, definição nem tradução (RF-005 da E3), com os
 * botões de áudio (RF-007). Os botões não podem ficar dentro do botão que revela o verso: este
 * cobre o cartão por baixo deles.
 */
export function CardFront({ term, front, onReveal }: CardFrontProps) {
  return (
    <div
      className={cn(
        "bg-card relative w-full space-y-4 rounded-xl border p-6 text-left",
        onReveal && "hover:bg-muted/50 min-h-48",
      )}
    >
      {onReveal && (
        <button
          type="button"
          onClick={onReveal}
          aria-label="Toque para ver o verso"
          className="focus-visible:ring-ring/50 absolute inset-0 rounded-xl outline-none focus-visible:ring-3"
        />
      )}
      <div className="flex items-start gap-3">
        <p className="min-w-0 text-3xl font-semibold break-words">{term.text}</p>
        <span className="relative">
          <AudioButton audio={term.audio} label={term.text} variant="term" />
        </span>
      </div>
      {front && (
        <div className="flex items-start gap-2">
          <FrontSentence front={front} />
          <span className="relative pt-1">
            <SentenceAudio audio={front.audio} label={front.text} />
          </span>
        </div>
      )}
      {onReveal && (
        <span aria-hidden="true" className="text-muted-foreground block text-sm">
          Toque para ver o verso
        </span>
      )}
    </div>
  );
}
