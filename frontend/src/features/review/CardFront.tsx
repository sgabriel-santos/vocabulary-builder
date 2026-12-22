import { AudioButton } from "@/features/audio/AudioButton";
import { SentenceAudio } from "@/features/audio/SentenceAudio";
import { cn } from "@/lib/utils";

import { splitHighlight } from "./highlight";
import { RECALL_HINT } from "./labels";
import type { RecognitionCard } from "./session-query";

type Term = RecognitionCard["term"];
type Front = RecognitionCard["front"];

function FrontSentence({ front, compact }: { front: NonNullable<Front>; compact: boolean }) {
  const parts = splitHighlight(front.text, front.highlight);
  const className = cn("min-w-0 flex-1 leading-relaxed", compact ? "text-[0.9375rem]" : "text-lg");
  if (!parts) return <p className={className}>{front.text}</p>;
  return (
    <p className={className}>
      {parts.before}
      <mark className="bg-highlight rounded px-0.5 text-inherit">{parts.match}</mark>
      {parts.after}
    </p>
  );
}

interface CardFrontProps {
  term: Term;
  front: Front;
  /** Sem `onReveal`, a frente fica estática e compacta (acima das opções ou do verso). */
  onReveal?: () => void;
}

/**
 * Termo e frase com a forma marcada; sem IPA, definição nem tradução (RF-005 da E3), com os
 * botões de áudio (RF-007). Os botões não podem ficar dentro do botão que revela o verso: este
 * cobre o cartão por baixo deles.
 */
export function CardFront({ term, front, onReveal }: CardFrontProps) {
  const compact = !onReveal;
  return (
    <>
      <div
        className={cn(
          "bg-card relative w-full space-y-3 rounded-xl border text-left",
          compact ? "p-4 lg:p-6" : "p-6",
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
        <div className="flex items-center gap-3">
          <p
            className={cn(
              "font-heading min-w-0 font-bold break-words",
              compact ? "text-[1.625rem]" : "text-[2.125rem] leading-tight",
            )}
          >
            {term.text}
          </p>
          <span className="relative">
            <AudioButton audio={term.audio} label={term.text} variant="term" />
          </span>
        </div>
        {front && (
          <div className="flex items-start gap-3">
            <FrontSentence front={front} compact={compact} />
            <span className="relative">
              <SentenceAudio audio={front.audio} label={front.text} />
            </span>
          </div>
        )}
      </div>
      {onReveal && <p className="text-muted-foreground text-center text-sm">{RECALL_HINT}</p>}
    </>
  );
}
