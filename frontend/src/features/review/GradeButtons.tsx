import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { useIsDesktop } from "@/lib/useIsDesktop";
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
  const isDesktop = useIsDesktop();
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
              // Borda também no preenchido, para os quatro terem a mesma largura.
              "border-2",
              filled && "border-transparent",
              !filled && value === "again" && "text-danger-text hover:text-danger-text",
              filled &&
                value === "again" &&
                "bg-destructive hover:bg-destructive/80 text-white shadow-[0_3px_0_var(--destructive-strong)]",
            )}
            onClick={() => {
              onGrade(value);
            }}
          >
            {/* Selo fora da linha do intervalo: no celular "10 min · sugerida" não cabia. */}
            {isSuggested && (
              <span
                aria-hidden
                className="bg-foreground text-card absolute -top-2.5 left-1/2 -translate-x-1/2 rounded-full px-1.75 py-px text-[0.6875rem] leading-tight font-bold lg:-top-2.75 lg:px-2 lg:text-xs"
              >
                {SUGGESTED_LABEL}
                {isDesktop && " · Enter"}
              </span>
            )}
            <Kbd className={filled ? undefined : "text-muted-foreground"}>{String(index + 1)}</Kbd>
            <span className="flex flex-col items-center leading-tight lg:items-start">
              <span className="text-[0.9375rem] font-bold lg:text-base">{label}</span>
              <span className="text-xs font-normal lg:text-[0.8125rem]">{interval}</span>
            </span>
          </Button>
        );
      })}
    </ActionBand>
  );
}
