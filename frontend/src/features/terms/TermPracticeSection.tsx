import { Link } from "@tanstack/react-router";

import type { components } from "@/api/schema";
import { VERDICT_LABELS, VERDICT_MARKS } from "@/features/practice/labels";

import { formatDate } from "./format";

type TermPractice = components["schemas"]["TermPracticeOut"];

/** RF-016: rodadas em que o termo foi sorteado; a seção some sem rodadas. */
export function TermPracticeSection({ rounds }: { rounds: TermPractice[] }) {
  if (rounds.length === 0) return null;
  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-muted-foreground text-sm font-bold">Frases que você escreveu</h2>
      <ul className="bg-card divide-y rounded-xl border px-2">
        {rounds.map((round) => (
          <li key={round.round_id}>
            <Link
              to="/practice/rounds/$roundId"
              params={{ roundId: round.round_id }}
              className="hover:bg-muted/50 flex gap-2 rounded-md px-2 py-3"
            >
              <span role="img" aria-label={VERDICT_LABELS[round.verdict]}>
                {VERDICT_MARKS[round.verdict]}
              </span>
              <span className="min-w-0 space-y-0.5">
                <span className="block break-words">{round.last_text}</span>
                <span className="text-muted-foreground block text-sm">
                  {formatDate(round.created_at, { withTime: true })}
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
