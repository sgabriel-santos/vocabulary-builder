import { cn } from "@/lib/utils";

import { splitHighlight } from "./highlight";
import type { ReviewCard } from "./session-query";

function FrontSentence({ front }: { front: NonNullable<ReviewCard["front"]> }) {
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
  card: ReviewCard;
  /** Sem `onReveal`, a frente fica estática (acima do verso). */
  onReveal?: () => void;
}

/** Termo e frase com a forma marcada; sem IPA, definição nem tradução (RF-005). */
export function CardFront({ card, onReveal }: CardFrontProps) {
  const content = (
    <>
      <p className="text-3xl font-semibold break-words">{card.term.text}</p>
      {card.front && <FrontSentence front={card.front} />}
    </>
  );
  const boxClass = "bg-card w-full space-y-4 rounded-xl border p-6 text-left";

  if (!onReveal) return <div className={boxClass}>{content}</div>;
  return (
    <button
      type="button"
      onClick={onReveal}
      className={cn(
        boxClass,
        "hover:bg-muted/50 focus-visible:ring-ring/50 min-h-48 outline-none focus-visible:ring-3",
      )}
    >
      {content}
      <span className="text-muted-foreground block text-sm">Toque para ver o verso</span>
    </button>
  );
}
