import { ArrowUpDownIcon, SearchIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";

import { CHIPS, type Counts, type Filter, matches } from "./filters";
import { SORT_OPTIONS, type TermSort } from "./search-params";

export const SEARCH_DEBOUNCE_MS = 300;

export function TermSearch({
  q,
  onQChange,
  className,
}: {
  q: string;
  onQChange: (q: string) => void;
  className?: string;
}) {
  const [text, setText] = useState(q);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  // Acompanha mudanças externas de `q` (ex.: voltar no histórico).
  const [syncedQ, setSyncedQ] = useState(q);
  if (q !== syncedQ) {
    setSyncedQ(q);
    setText(q);
  }

  useEffect(
    () => () => {
      clearTimeout(timer.current);
    },
    [],
  );

  function handleTextChange(value: string) {
    setText(value);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      onQChange(value);
    }, SEARCH_DEBOUNCE_MS);
  }

  return (
    <label
      className={cn(
        "bg-card focus-within:border-ring focus-within:ring-ring/50 flex h-11.5 items-center gap-2 rounded-lg border px-3.5 focus-within:ring-3 lg:h-10.5 lg:rounded-[0.75rem] lg:px-3",
        className,
      )}
    >
      <SearchIcon
        aria-hidden="true"
        className="text-muted-foreground size-5 shrink-0 lg:size-4.5"
      />
      <input
        type="search"
        aria-label="Buscar termos"
        placeholder="Buscar termo ou tradução"
        className="placeholder:text-muted-foreground min-w-0 flex-1 bg-transparent text-base outline-none lg:text-[0.9375rem]"
        value={text}
        onChange={(event) => {
          handleTextChange(event.target.value);
        }}
      />
    </label>
  );
}

export function FilterChips({
  status,
  mastery,
  counts,
  onChange,
}: Filter & { counts: Counts | undefined; onChange: (filter: Filter) => void }) {
  return (
    <div role="group" aria-label="Filtros" className="contents">
      {CHIPS.map((chip) => {
        const active = matches(chip, { status, mastery });
        const count = counts?.[chip.count];
        if (chip.conditional && !active && !count) return null;
        return (
          <button
            key={chip.label}
            type="button"
            aria-pressed={active}
            className={cn(
              "focus-visible:ring-ring/50 relative h-9 shrink-0 rounded-full border px-3.5 text-sm font-semibold outline-none after:absolute after:inset-x-0 after:-inset-y-1 focus-visible:ring-3",
              active ? "border-primary bg-primary text-primary-foreground" : "bg-card",
            )}
            onClick={() => {
              onChange({ status: chip.status, mastery: chip.mastery });
            }}
          >
            {count === undefined ? chip.label : `${chip.label} · ${String(count)}`}
          </button>
        );
      })}
    </div>
  );
}

export function SortSelect({
  sort,
  onSortChange,
  className,
}: {
  sort: TermSort;
  onSortChange: (sort: TermSort) => void;
  className?: string;
}) {
  return (
    <Select
      items={SORT_OPTIONS}
      value={sort}
      onValueChange={(value) => {
        if (value) onSortChange(value);
      }}
    >
      <SelectTrigger
        aria-label="Ordenação"
        size="sm"
        // Discreta como no quadro: sem caixa nem a seta do componente.
        className={cn(
          "text-foreground shrink-0 gap-1 border-0 bg-transparent px-0 font-semibold [&>svg:last-child]:hidden",
          className,
        )}
      >
        <ArrowUpDownIcon aria-hidden="true" className="text-muted-foreground size-4" />
        <SelectValue />
      </SelectTrigger>
      <SelectContent alignItemWithTrigger={false} align="end" className="w-auto">
        {SORT_OPTIONS.map((option) => (
          <SelectItem key={option.value} value={option.value}>
            {option.label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
