import { Link } from "@tanstack/react-router";
import { ChevronRightIcon, FlameIcon } from "lucide-react";

import type { components } from "@/api/schema";

import { streakText } from "./streak-text";
import { WeekStrip } from "./WeekStrip";

type Progress = components["schemas"]["ProgressResponse"];

/** Cartão completo da ofensiva; o cartão todo abre o calendário (RF-009). */
export function StreakCard({ progress }: { progress: Progress }) {
  const { title, support } = streakText(progress);
  return (
    <div className="bg-card relative flex flex-col gap-3.5 rounded-xl border p-4">
      {/* A semana fica fora do link para não entrar no nome acessível dele */}
      <Link
        to="/streak"
        className="focus-visible:after:ring-ring flex items-center gap-3 outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:after:ring-3"
      >
        <span
          aria-hidden="true"
          className="bg-streak-soft text-streak flex size-12 shrink-0 items-center justify-center rounded-lg"
        >
          <FlameIcon className="size-7.5" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="font-heading block text-[1.3125rem] leading-tight font-bold">
            {title}
          </span>
          <span className="text-muted-foreground block text-sm">{support}</span>
        </span>
        <span className="sr-only">Ver calendário</span>
        <ChevronRightIcon aria-hidden="true" className="text-muted-foreground size-5 shrink-0" />
      </Link>
      <WeekStrip week={progress.week} today={progress.today} />
    </div>
  );
}
