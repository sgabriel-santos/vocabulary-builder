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

/** Os 7 dias da faixa e `today` vêm do servidor; os dias depois de hoje ainda estão por vir. */
export function WeekStrip({ week, today }: { week: DayMark[]; today: string }) {
  return (
    <ul className="flex justify-between">
      {week.map(({ date, studied }) => {
        const day = new Date(`${date}T00:00:00Z`);
        const isToday = date === today;
        const status = studied ? "estudado" : date > today ? "por vir" : "não estudado";
        return (
          <li
            key={date}
            aria-current={isToday ? "date" : undefined}
            className="flex w-7.5 flex-col items-center gap-1 lg:w-10"
          >
            <span className="sr-only">
              {`${isToday ? "Hoje, " : ""}${longDay.format(day)}: ${status}`}
            </span>
            <span
              aria-hidden="true"
              className={cn(
                "text-xs whitespace-nowrap lg:text-[0.8125rem]",
                isToday ? "font-bold" : "text-muted-foreground uppercase",
              )}
            >
              {isToday ? "Hoje" : letter.format(day)}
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
