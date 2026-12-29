import { Link, type LinkProps } from "@tanstack/react-router";

import type { components } from "@/api/schema";
import type { AiBlock } from "@/features/ai-usage/limit-messages";
import { formatDue } from "@/features/review/format-due";
import { cn } from "@/lib/utils";

import { formatDayMonth } from "./format";
import { secondaryText } from "./secondary-text";
import { TermState } from "./TermPills";

type Item = components["schemas"]["TermListItemResponse"];

const HEADERS = ["Termo", "Tradução", "Força", "Próxima revisão", "Capturado"];

function nextReview(item: Item): string {
  return item.review ? formatDue(item.review.due_in_days, item.review.suspended) : "—";
}

/** Tabela do desktop; a linha inteira é o link do termo. */
export function TermTable({
  items,
  block,
  selected,
  linkTo,
}: {
  items: Item[];
  block: AiBlock | null | undefined;
  selected: string | undefined;
  linkTo: (id: string) => LinkProps;
}) {
  return (
    <div className="bg-card overflow-x-auto rounded-[1rem] border">
      <table className="w-full text-[0.9375rem]">
        <thead>
          <tr className="border-b">
            {HEADERS.map((header) => (
              <th
                key={header}
                scope="col"
                className="text-muted-foreground px-2 py-2.5 text-left text-xs font-bold tracking-[0.05em] uppercase first:pl-4 last:pr-4"
              >
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr
              key={item.id}
              data-selected={item.id === selected || undefined}
              className={cn(
                "hover:bg-muted data-selected:bg-secondary relative border-b last:border-b-0",
              )}
            >
              <td className="px-4 py-3 font-bold break-words">
                <Link
                  {...linkTo(item.id)}
                  activeOptions={{ exact: true }}
                  aria-current={item.id === selected ? "true" : undefined}
                  className="focus-visible:after:ring-ring outline-none after:absolute after:inset-0 focus-visible:after:ring-3 focus-visible:after:ring-inset"
                >
                  {item.text}
                </Link>
              </td>
              <td className="text-muted-foreground px-2 py-3">{secondaryText(item, block)}</td>
              <td className="px-2 py-3">
                <span className="in-data-selected:**:data-[slot=status-pill]:bg-card flex justify-start">
                  <TermState item={item} />
                </span>
              </td>
              <td className="text-muted-foreground px-2 py-3">{nextReview(item)}</td>
              <td className="text-muted-foreground py-3 pr-4 pl-2 tabular-nums">
                {formatDayMonth(item.created_at)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
