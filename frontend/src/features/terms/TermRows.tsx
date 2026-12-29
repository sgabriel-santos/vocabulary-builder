import { Link } from "@tanstack/react-router";

import type { components } from "@/api/schema";
import type { AiBlock } from "@/features/ai-usage/limit-messages";

import { secondaryText } from "./secondary-text";
import { TermState } from "./TermPills";

type Item = components["schemas"]["TermListItemResponse"];

/** Lista do celular, de ponta a ponta. */
export function TermRows({ items, block }: { items: Item[]; block: AiBlock | null | undefined }) {
  return (
    <ul className="bg-card -mx-4 border-t">
      {items.map((item) => (
        <li key={item.id} className="border-b">
          <Link
            to="/terms/$termId"
            params={{ termId: item.id }}
            className="focus-visible:ring-ring flex items-center gap-3 px-4 py-3 outline-none focus-visible:ring-3 focus-visible:ring-inset"
          >
            <span className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="text-[1.0625rem] font-bold break-words">{item.text}</span>
              <span className="text-muted-foreground truncate text-sm">
                {secondaryText(item, block)}
              </span>
            </span>
            <TermState item={item} />
          </Link>
        </li>
      ))}
    </ul>
  );
}
