import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { ActionBand } from "./ActionBand";
import { formatInterval } from "./format-interval";
import { Kbd } from "./Kbd";
import { RATINGS, type Rating, SUGGESTED_LABEL } from "./labels";

interface GradeButtonsProps {
  intervals: components["schemas"]["GradeIntervals"];
  disabled: boolean;
  /** Nota sugerida pelo exercício (RF-012): botão destacado. */
  suggested?: Rating | null;
  onGrade: (rating: Rating) => void;
}

/** Fixos embaixo, ao alcance do polegar (RF-007). */
export function GradeButtons({ intervals, disabled, suggested, onGrade }: GradeButtonsProps) {
  return (
    <ActionBand>
      {RATINGS.map(({ value, label }, index) => {
        const interval = formatInterval(intervals[value]);
        const isSuggested = value === suggested;
        // Com sugestão, só ela fica preenchida: o Good preenchido de sempre puxava o olho
        // para longe da nota sugerida.
        const filled = suggested ? isSuggested : value === "good";
        return (
          <Button
            key={value}
            variant={filled ? "default" : "outline"}
            aria-label={`${label} · ${interval}${isSuggested ? ` · ${SUGGESTED_LABEL}` : ""}`}
            disabled={disabled}
            data-suggested={isSuggested || undefined}
            data-filled={filled || undefined}
            className={cn(
              "relative h-full min-w-0 flex-1 gap-3 px-1",
              !filled && value === "again" && "text-danger-text hover:text-danger-text",
              filled && value === "again" && "bg-destructive hover:bg-destructive/80 text-white",
            )}
            onClick={() => {
              onGrade(value);
            }}
          >
            {/* Selo fora da linha do intervalo: no celular "10 min · sugerida" não cabia. */}
            {isSuggested && (
              <span
                aria-hidden
                className="bg-foreground text-background ring-background absolute -top-2 left-1/2 -translate-x-1/2 rounded-full px-1.5 text-[10px] leading-4 font-medium ring-2"
              >
                {SUGGESTED_LABEL}
              </span>
            )}
            <Kbd>{String(index + 1)}</Kbd>
            <span className="flex flex-col items-center gap-0.5 lg:items-start">
              <span className="font-bold">{label}</span>
              <span className="text-xs font-medium">{interval}</span>
            </span>
          </Button>
        );
      })}
    </ActionBand>
  );
}
