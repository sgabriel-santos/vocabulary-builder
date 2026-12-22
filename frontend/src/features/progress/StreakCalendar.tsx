import { useQuery } from "@tanstack/react-query";
import { ChevronLeftIcon, ChevronRightIcon } from "lucide-react";

import { Notice } from "@/components/feedback/Notice";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

import { longMonth, monthDays, monthTitle, weekColumn } from "./month";
import { calendarQueryOptions } from "./queries";
import { days as dayCount } from "./streak-text";

const WEEKDAYS = ["S", "T", "Q", "Q", "S", "S", "D"];

/** Botão de navegação; `null` desenha só o espaço dele (o outro mês tem o botão). */
export type MonthStep = { onClick: () => void; disabled: boolean } | null;

function Step({ step, label, next }: { step: MonthStep; label: string; next?: boolean }) {
  const Icon = next ? ChevronRightIcon : ChevronLeftIcon;
  if (!step) return <span className="size-11" />;
  return (
    <Button
      variant="ghost"
      size="icon"
      className="disabled:opacity-35"
      aria-label={label}
      disabled={step.disabled}
      onClick={step.onClick}
    >
      <Icon aria-hidden="true" className="size-5.5" />
    </Button>
  );
}

/** Um mês com os dias estudados; os seguidos se ligam dentro da semana. Nada é clicável. */
export function StreakCalendar({
  month,
  today,
  previous,
  next,
}: {
  month: string;
  today: string;
  previous: MonthStep;
  next: MonthStep;
}) {
  const calendar = useQuery(calendarQueryOptions(month));
  const studied = new Set(calendar.data?.days);
  const dates = monthDays(month);
  const title = monthTitle(month);

  let body;
  if (calendar.data) {
    body = (
      <div className="grid grid-cols-7 gap-y-2">
        {WEEKDAYS.map((letter, index) => (
          <span
            key={index}
            aria-hidden="true"
            className="text-muted-foreground pb-1 text-center text-xs font-bold"
          >
            {letter}
          </span>
        ))}
        {dates.map((date, index) => {
          const isStudied = studied.has(date);
          const isToday = date === today;
          const column = weekColumn(date);
          const before = dates[index - 1];
          const after = dates[index + 1];
          const linkedBefore = isStudied && column > 0 && !!before && studied.has(before);
          const linkedAfter = isStudied && column < 6 && !!after && studied.has(after);
          const label = [
            `${String(index + 1)} de ${longMonth(month)}`,
            isToday && "hoje",
            date <= today && (isStudied ? "estudado" : "não estudado"),
          ]
            .filter(Boolean)
            .join(", ");
          return (
            <span
              key={date}
              role="img"
              aria-label={label}
              data-linked-before={linkedBefore || undefined}
              data-linked-after={linkedAfter || undefined}
              style={index === 0 ? { gridColumnStart: column + 1 } : undefined}
              className="relative flex h-10 items-center justify-center lg:h-11"
            >
              {linkedBefore && <span className="bg-streak-soft absolute inset-y-0 left-0 w-1/2" />}
              {linkedAfter && <span className="bg-streak-soft absolute inset-y-0 right-0 w-1/2" />}
              <span
                className={cn(
                  "relative flex size-10 items-center justify-center rounded-full text-[0.9375rem] lg:size-11",
                  isStudied
                    ? cn(
                        "font-bold",
                        isToday ? "bg-coral text-foreground" : "bg-streak-soft text-streak-on-soft",
                      )
                    : isToday
                      ? "border-coral border-2 border-dashed font-bold"
                      : "text-muted-foreground",
                )}
              >
                {index + 1}
              </span>
            </span>
          );
        })}
      </div>
    );
  } else if (calendar.isError) {
    body = (
      <Notice
        tone="danger"
        title="Não foi possível carregar o calendário."
        action={
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              void calendar.refetch();
            }}
          >
            Tentar de novo
          </Button>
        }
      />
    );
  } else {
    body = (
      <div role="status">
        <span className="sr-only">Carregando…</span>
        <Skeleton aria-hidden="true" className="h-60 rounded-lg" />
      </div>
    );
  }

  return (
    <section
      aria-label={title}
      className="bg-card flex flex-col gap-2 rounded-xl border px-3.5 pt-3 pb-4.5"
    >
      <div className="flex items-center justify-between gap-2">
        <Step step={previous} label="Mês anterior" />
        <div className="text-center">
          <h2 className="font-heading text-lg leading-tight font-bold">{title}</h2>
          {calendar.data && (
            <p className="text-muted-foreground text-[0.8125rem]">
              {dayCount(studied.size)} {studied.size === 1 ? "estudado" : "estudados"}
            </p>
          )}
        </div>
        <Step step={next} label="Próximo mês" next />
      </div>
      {body}
    </section>
  );
}
