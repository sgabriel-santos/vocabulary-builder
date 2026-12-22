import { Link } from "@tanstack/react-router";

import type { components } from "@/api/schema";
import { useIsDesktop } from "@/lib/useIsDesktop";
import { cn } from "@/lib/utils";

type Counts = components["schemas"]["TermCountsResponse"];

const BOXES = [
  { key: "new", label: "Novos", tone: "text-muted-foreground" },
  { key: "learning", label: "Aprendendo", tone: "text-warning-text" },
  { key: "review", label: "Em revisão", tone: "text-primary" },
  { key: "mastered", label: "Dominados", tone: "text-success-text" },
  { key: "leech", label: "Problemáticos", tone: "text-danger-text" },
] as const;

/** Termos por estado (RN-007); cada caixa abre a lista já filtrada. */
export function VocabularyCounts({ counts }: { counts: Counts }) {
  const isDesktop = useIsDesktop();
  const total = `${String(counts.total)} ${counts.total === 1 ? "termo" : "termos"}`;
  return (
    <section aria-labelledby="vocabulary-title" className="flex flex-col gap-2 lg:gap-3">
      <div className="flex items-baseline justify-between gap-2">
        <h2 id="vocabulary-title" className="lg:font-heading text-sm font-bold lg:text-lg">
          Seu vocabulário
        </h2>
        {isDesktop ? (
          <Link to="/terms" className="text-primary text-sm font-bold underline underline-offset-2">
            {counts.total === 1 ? "Ver 1 termo" : `Ver os ${total}`}
          </Link>
        ) : (
          <span className="text-muted-foreground text-sm">{total}</span>
        )}
      </div>
      <ul className="grid grid-cols-2 gap-2 lg:grid-cols-[repeat(auto-fit,minmax(140px,1fr))] lg:gap-3">
        {BOXES.filter(({ key }) => key !== "leech" || counts.leech > 0).map(
          ({ key, label, tone }) => (
            <li key={key}>
              <Link
                to="/terms"
                search={{ mastery: key }}
                className="bg-card hover:bg-muted focus-visible:ring-ring block rounded-lg border px-3 py-2.5 outline-none focus-visible:ring-3 lg:rounded-xl lg:px-4.5 lg:py-4"
              >
                <span
                  className={cn(
                    "font-heading block text-[1.375rem] leading-tight font-bold lg:text-[2rem]",
                    tone,
                  )}
                >
                  {counts[key]}
                </span>{" "}
                <span className="text-muted-foreground block text-[0.8125rem] lg:text-sm">
                  {label}
                </span>
              </Link>
            </li>
          ),
        )}
      </ul>
    </section>
  );
}
