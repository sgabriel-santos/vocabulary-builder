import { Link } from "@tanstack/react-router";
import { ChevronRightIcon } from "lucide-react";

import type { components } from "@/api/schema";

import { StreakBadge } from "./StreakBadge";
import { streakText } from "./streak-text";
import { WeekStrip } from "./WeekStrip";

type Progress = components["schemas"]["ProgressResponse"];

/** Cartão completo da ofensiva; o cartão todo abre o calendário (RF-009). */
export function StreakCard({ progress }: { progress: Progress }) {
  const { title, support } = streakText(progress);
  return (
    <div className="bg-card relative flex min-w-0 flex-col justify-between gap-3.5 rounded-xl border p-4 lg:gap-6 lg:px-6 lg:py-5.5">
      {/* A faixa de dias fica fora do link para não entrar no nome acessível dele */}
      <Link
        to="/streak"
        className="focus-visible:after:ring-ring flex items-center gap-3 outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:after:ring-3 lg:gap-4"
      >
        <StreakBadge
          situation={progress.situation}
          className="size-12 rounded-lg lg:size-16 lg:rounded-xl"
        />
        <span className="min-w-0 flex-1">
          <span className="font-heading block text-[1.3125rem] leading-tight font-bold lg:text-[1.75rem]">
            {title}
          </span>
          <span className="text-muted-foreground block text-sm lg:text-[0.9375rem]">{support}</span>
        </span>
        <span className="sr-only">Ver calendário</span>
        <ChevronRightIcon aria-hidden="true" className="text-muted-foreground size-5 shrink-0" />
      </Link>
      <WeekStrip week={progress.week} today={progress.today} />
    </div>
  );
}
