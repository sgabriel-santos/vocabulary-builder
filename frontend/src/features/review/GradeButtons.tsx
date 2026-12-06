import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";

import { formatInterval } from "./format-interval";
import { RATINGS, type Rating } from "./labels";

interface GradeButtonsProps {
  intervals: components["schemas"]["GradeIntervals"];
  disabled: boolean;
  onGrade: (rating: Rating) => void;
}

/** Fixos embaixo, ao alcance do polegar (RF-007). */
export function GradeButtons({ intervals, disabled, onGrade }: GradeButtonsProps) {
  return (
    <div className="bg-background fixed inset-x-0 bottom-0 z-10 border-t pt-3 pr-[max(1rem,env(safe-area-inset-right))] pb-[calc(0.75rem+env(safe-area-inset-bottom))] pl-[max(1rem,env(safe-area-inset-left))]">
      <div className="mx-auto grid max-w-2xl grid-cols-4 gap-2">
        {RATINGS.map(({ value, label }) => {
          const interval = formatInterval(intervals[value]);
          return (
            <Button
              key={value}
              variant={value === "again" ? "destructive" : value === "good" ? "default" : "outline"}
              aria-label={`${label} · ${interval}`}
              disabled={disabled}
              className="h-14 flex-col gap-0.5"
              onClick={() => {
                onGrade(value);
              }}
            >
              <span className="font-medium">{label}</span>
              <span className="text-xs opacity-80">{interval}</span>
            </Button>
          );
        })}
      </div>
    </div>
  );
}
