import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { FlameIcon } from "lucide-react";

import { reviewSessionQueryOptions } from "@/features/review/session-query";

import { GoalBar } from "./GoalBar";
import { progressQueryOptions } from "./queries";
import { days } from "./streak-text";

/** Resumo da ofensiva e da meta no menu do desktop (RF-003); sem dados, não aparece. */
export function StreakMiniCard() {
  const progress = useQuery(progressQueryOptions()).data;
  const goal = useQuery({ ...reviewSessionQueryOptions(), retryOnMount: false }).data?.summary.goal;
  if (!progress) return null;

  const streak = days(progress.current_streak);
  const goalLabel =
    goal && goal.total > 0
      ? `. Meta de hoje: ${String(goal.done)} de ${String(goal.total)} ${goal.total === 1 ? "cartão" : "cartões"}`
      : "";

  return (
    <Link
      to="/streak"
      aria-label={`Ofensiva de ${streak}${goalLabel}`}
      className="hover:bg-muted focus-visible:ring-ring flex flex-col gap-2.5 rounded-lg border p-3 outline-none focus-visible:ring-3"
    >
      <span className="flex items-center gap-2.5">
        <span className="bg-streak-soft text-streak flex size-9 shrink-0 items-center justify-center rounded-[10px]">
          <FlameIcon aria-hidden="true" className="size-5.5" />
        </span>
        <span className="flex flex-col">
          <span className="font-heading text-base font-bold">{streak}</span>
          <span className="text-muted-foreground text-[0.8125rem]">de ofensiva</span>
        </span>
      </span>
      {goal && <GoalBar done={goal.done} total={goal.total} compact />}
    </Link>
  );
}
