import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { formatInterval } from "./format-interval";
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
    <div className="bg-background fixed inset-x-0 bottom-0 z-10 border-t pt-3 pr-[max(1rem,env(safe-area-inset-right))] pb-[calc(0.75rem+env(safe-area-inset-bottom))] pl-[max(1rem,env(safe-area-inset-left))]">
      <div className="mx-auto grid max-w-2xl grid-cols-4 gap-2">
        {RATINGS.map(({ value, label }) => {
          const interval = formatInterval(intervals[value]);
          const isSuggested = value === suggested;
          // Com sugestão, só ela fica preenchida: o Good preenchido de sempre puxava o olho
          // para longe da nota sugerida.
          const filled = suggested ? isSuggested : value === "good";
          return (
            <Button
              key={value}
              variant={value === "again" ? "destructive" : filled ? "default" : "outline"}
              aria-label={`${label} · ${interval}${isSuggested ? ` · ${SUGGESTED_LABEL}` : ""}`}
              disabled={disabled}
              data-suggested={isSuggested || undefined}
              data-filled={filled || undefined}
              className={cn(
                "h-14 flex-col gap-0.5",
                filled && value === "again" && "bg-destructive hover:bg-destructive/80 text-white",
              )}
              onClick={() => {
                onGrade(value);
              }}
            >
              <span className="font-medium">{label}</span>
              <span className="text-xs opacity-80">
                {isSuggested ? `${interval} · ${SUGGESTED_LABEL}` : interval}
              </span>
            </Button>
          );
        })}
      </div>
    </div>
  );
}
