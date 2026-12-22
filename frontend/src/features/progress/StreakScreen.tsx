import { useQuery } from "@tanstack/react-query";
import { FlameIcon } from "lucide-react";
import { useState } from "react";

import type { components } from "@/api/schema";
import { ErrorState } from "@/components/feedback/ErrorState";
import { CardSkeleton } from "@/components/feedback/skeletons";
import { PageHeader } from "@/components/layout/PageHeader";
import { useIsDesktop } from "@/lib/useIsDesktop";

import { addMonths, monthOf } from "./month";
import { progressQueryOptions } from "./queries";
import { StreakCalendar } from "./StreakCalendar";
import { days, streakText } from "./streak-text";

type Progress = components["schemas"]["ProgressResponse"];

function Total({ value, label }: { value: number; label: string }) {
  return (
    <div className="bg-card flex-1 rounded-xl border px-4 py-3.5">
      <p className="font-heading text-2xl font-bold">{days(value)}</p>
      <p className="text-muted-foreground text-sm">{label}</p>
    </div>
  );
}

function Calendars({ today, first }: { today: string; first: string }) {
  const isDesktop = useIsDesktop();
  const current = monthOf(today);
  // No desktop aparecem o mês escolhido e o anterior; o primeiro nunca fica sozinho à direita.
  const second = addMonths(first, 1);
  const earliest = !isDesktop ? first : second < current ? second : current;
  const [chosen, setChosen] = useState(current);
  const month = chosen < earliest ? earliest : chosen;
  const previousMonth = addMonths(month, -1);
  const pair = isDesktop && previousMonth >= first;

  const previous = {
    disabled: month <= earliest,
    onClick: () => {
      setChosen(previousMonth);
    },
  };
  const next = {
    disabled: month >= current,
    onClick: () => {
      setChosen(addMonths(month, 1));
    },
  };

  // `key` pela posição, não pelo mês: remontar ao navegar tiraria o foco do botão.
  return (
    <div className="flex flex-col gap-3.5 lg:grid lg:grid-cols-2 lg:items-start lg:gap-5">
      {pair && (
        <StreakCalendar
          key="left"
          month={previousMonth}
          today={today}
          previous={previous}
          next={null}
        />
      )}
      <StreakCalendar
        key="right"
        month={month}
        today={today}
        previous={pair ? null : previous}
        next={next}
      />
    </div>
  );
}

function Content({ progress }: { progress: Progress }) {
  const { situation, current_streak, best_streak, total_days, first_day, today } = progress;
  const support = situation === "studied_today" ? "Hoje já conta" : streakText(progress).support;

  return (
    <>
      <div className="flex flex-col gap-2.5 lg:flex-row lg:gap-5">
        <div className="bg-card flex flex-1 items-center gap-3.5 rounded-xl border p-4.5">
          <span
            aria-hidden="true"
            className="bg-streak-soft text-streak flex size-14 shrink-0 items-center justify-center rounded-xl"
          >
            <FlameIcon className="size-8" />
          </span>
          <div>
            <p className="font-heading text-[1.75rem] leading-tight font-bold">
              {days(current_streak)}
            </p>
            <p className="text-muted-foreground text-[0.9375rem]">{support}</p>
          </div>
        </div>
        <div className="flex flex-1 gap-2.5 lg:gap-5">
          <Total value={best_streak} label="Recorde" />
          <Total value={total_days} label="Total estudado" />
        </div>
      </div>
      <Calendars today={today} first={monthOf(first_day ?? today)} />
      <p className="text-muted-foreground text-center text-sm">
        Uma revisão ou uma prática já marca o dia, em qualquer idioma. O dia vira à meia-noite.
      </p>
    </>
  );
}

/** Tela Ofensiva (RF-009). */
export function StreakScreen() {
  const progress = useQuery(progressQueryOptions());

  let body;
  if (progress.data) {
    body = <Content progress={progress.data} />;
  } else if (progress.isError) {
    body = (
      <ErrorState
        what="seu progresso"
        onRetry={() => {
          void progress.refetch();
        }}
      />
    );
  } else {
    body = <CardSkeleton />;
  }

  return (
    <section className="flex flex-col gap-3.5 lg:gap-5">
      <PageHeader title="Ofensiva" backTo="/" />
      {body}
    </section>
  );
}
