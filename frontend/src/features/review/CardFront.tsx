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
  const className = cn(
    "leading-[1.55]",
    compact ? "text-[0.9375rem] lg:text-lg" : "text-[1.0625rem] lg:text-[1.3125rem]",
  );
  if (!parts) return <p className={className}>{front.text}</p>;
  return (
    <p className={className}>
      {parts.before}
      <mark className="bg-highlight rounded-[4px] px-[3px] text-inherit">{parts.match}</mark>
      {parts.after}
    </p>
  );
}

interface CardFrontProps {
  term: Term;
  front: Front;
  /** Tradução da frase, só depois da resposta. */
  translation?: string | null;
  /** Sem `onReveal`, a frente fica estática e compacta (acima das opções ou do verso). */
  onReveal?: () => void;
}

/**
 * Termo e frase com a forma marcada; sem IPA, definição nem tradução (RF-005 da E3), com os
 * botões de áudio (RF-007). Os botões não podem ficar dentro do botão que revela o verso: este
 * cobre o cartão por baixo deles.
 */
export function CardFront({ term, front, translation, onReveal }: CardFrontProps) {
  const compact = !onReveal;
  return (
    <>
      <div
        className={cn(
          "bg-card relative w-full space-y-3 rounded-xl border text-left lg:space-y-4.5",
          compact ? "p-4 lg:px-7 lg:py-6.5" : "p-5.5 lg:px-10 lg:py-9",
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
        <div className="flex items-center gap-2.5 lg:gap-3.5">
          <p
            className={cn(
              "font-heading min-w-0 leading-tight font-bold tracking-[-0.01em] break-words",
              compact ? "text-[1.625rem] lg:text-[2.125rem]" : "text-[2.125rem] lg:text-5xl",
            )}
          >
            {term.text}
          </p>
          <span className="relative">
            <AudioButton audio={term.audio} label={term.text} variant="term" />
          </span>
        </div>
        {front && (
          <div className={cn("flex items-start gap-2.5", !translation && "lg:items-center")}>
            <div className="min-w-0 flex-1 space-y-1">
              <FrontSentence front={front} compact={compact} />
              {translation && (
                <p className="text-muted-foreground motion-safe:animate-answer-rise text-sm leading-normal lg:text-base">
                  {translation}
                </p>
              )}
            </div>
            <span className="relative">
              <SentenceAudio audio={front.audio} label={front.text} />
            </span>
          </div>
        )}
      </div>
      {onReveal && (
        <p className="text-muted-foreground text-center text-sm lg:text-[0.9375rem]">
          {RECALL_HINT}
        </p>
      )}
    </>
  );
}
