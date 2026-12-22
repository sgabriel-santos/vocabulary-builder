import { CheckIcon } from "lucide-react";

import type { components } from "@/api/schema";
import { cn } from "@/lib/utils";

type DayMark = components["schemas"]["DayMarkOut"];

// UTC nos dois lados: a data do servidor não pode mudar de dia com o fuso do aparelho.
const longDay = new Intl.DateTimeFormat("pt-BR", {
  weekday: "long",
  day: "numeric",
  month: "long",
  timeZone: "UTC",
});
const letter = new Intl.DateTimeFormat("pt-BR", { weekday: "narrow", timeZone: "UTC" });

/** A semana de segunda a domingo; `today` vem do servidor. */
export function WeekStrip({ week, today }: { week: DayMark[]; today: string }) {
  return (
    <ul className="flex justify-between">
      {week.map(({ date, studied }) => {
        const day = new Date(`${date}T00:00:00Z`);
        const isToday = date === today;
        return (
          <li
            key={date}
            aria-current={isToday ? "date" : undefined}
            className="flex flex-col items-center gap-1"
          >
            <span className="sr-only">
              {`${isToday ? "Hoje, " : ""}${longDay.format(day)}: ${studied ? "estudado" : "não estudado"}`}
            </span>
            <span
              aria-hidden="true"
              className="text-muted-foreground text-xs uppercase lg:text-[0.8125rem]"
            >
              {letter.format(day)}
            </span>
            <span
              aria-hidden="true"
              className={cn(
                "flex size-7.5 items-center justify-center rounded-full lg:size-10",
                studied
                  ? isToday
                    ? "bg-coral text-foreground"
                    : "bg-streak-soft text-streak-on-soft"
                  : isToday
                    ? "border-coral bg-card border-2 border-dashed"
                    : "bg-muted",
              )}
            >
              {studied && <CheckIcon className="size-4" strokeWidth={3} />}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
