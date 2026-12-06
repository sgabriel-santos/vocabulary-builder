import { SearchIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

import {
  MASTERY_OPTIONS,
  type MasteryFilter,
  SORT_OPTIONS,
  STATUS_OPTIONS,
  type TermSort,
  type TermStatusFilter,
} from "./search-params";

export const SEARCH_DEBOUNCE_MS = 300;

interface TermListToolbarProps {
  q: string;
  sort: TermSort;
  status: TermStatusFilter;
  mastery: MasteryFilter;
  onQChange: (q: string) => void;
  onSortChange: (sort: TermSort) => void;
  onStatusChange: (status: TermStatusFilter) => void;
  onMasteryChange: (mastery: MasteryFilter) => void;
}

export function TermListToolbar({
  q,
  sort,
  status,
  mastery,
  onQChange,
  onSortChange,
  onStatusChange,
  onMasteryChange,
}: TermListToolbarProps) {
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
    <div className="flex flex-col gap-2 sm:flex-row">
      <div className="relative flex-1">
        <SearchIcon className="text-muted-foreground pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2" />
        <Input
          type="search"
          aria-label="Buscar termos"
          placeholder="Buscar"
          className="pl-8"
          value={text}
          onChange={(event) => {
            handleTextChange(event.target.value);
          }}
        />
      </div>
      <Select
        items={STATUS_OPTIONS}
        value={status}
        onValueChange={(value) => {
          if (value) onStatusChange(value);
        }}
      >
        <SelectTrigger aria-label="Status" className="w-full sm:w-44">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {STATUS_OPTIONS.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Select
        items={MASTERY_OPTIONS}
        value={mastery}
        onValueChange={(value) => {
          if (value) onMasteryChange(value);
        }}
      >
        <SelectTrigger aria-label="Domínio" className="w-full sm:w-40">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {MASTERY_OPTIONS.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <Select
        items={SORT_OPTIONS}
        value={sort}
        onValueChange={(value) => {
          if (value) onSortChange(value);
        }}
      >
        <SelectTrigger aria-label="Ordenação" className="w-full sm:w-48">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {SORT_OPTIONS.map((option) => (
            <SelectItem key={option.value} value={option.value}>
              {option.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
