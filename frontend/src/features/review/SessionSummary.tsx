import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { CheckIcon, FlameIcon } from "lucide-react";

import type { components } from "@/api/schema";
import { buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { progressQueryOptions } from "@/features/progress/queries";
import { days } from "@/features/progress/streak-text";
import { cn } from "@/lib/utils";

import { ContinueButton } from "./ContinueButton";
import { cards, tomorrowCards } from "./forecast";

type Summary = components["schemas"]["SessionSummarySchema"];

function Stat({ value, label, accent }: { value: string; label: string; accent?: boolean }) {
  return (
    <li className="bg-card flex-1 rounded-lg border px-1.5 py-3 lg:py-4">
      <span
        className={cn(
          "font-heading block text-2xl font-bold lg:text-[2.125rem]",
          accent && "text-success-text",
        )}
      >
        {value}
      </span>{" "}
      <span className="text-muted-foreground block text-[0.8125rem] lg:text-[0.9375rem]">
        {label}
      </span>
    </li>
  );
}

/** A ofensiva no título; sem ela (falha ou zero), a tela continua de pé (§6.12). */
function Headline({ done }: { done: number }) {
  // A nota acabou de mudar a ofensiva: o valor em cache é o de antes dela.
  const progress = useQuery({ ...progressQueryOptions(), refetchOnMount: "always" });
  const subtitle = `${cards(done)} hoje. Até amanhã.`;

  if (!progress.isFetchedAfterMount) {
    return (
      <div role="status" className="flex flex-col items-center gap-2">
        <span className="sr-only">Carregando…</span>
        <Skeleton aria-hidden="true" className="h-9 w-64" />
        <Skeleton aria-hidden="true" className="h-4 w-48" />
      </div>
    );
  }
  const streak = progress.isError ? 0 : (progress.data?.current_streak ?? 0);
  return (
    <div className="flex flex-col gap-1.5">
      <h1 className="font-heading text-3xl font-bold lg:text-[2.625rem]">
        {streak > 0 ? `${days(streak)} de ofensiva!` : "Sessão concluída"}
      </h1>
      <p className="text-muted-foreground lg:text-lg">
        {streak > 0 ? `Sessão concluída: ${subtitle}` : subtitle}
      </p>
    </div>
  );
}

/** Fim da sessão (RF-010): o que foi feito hoje, os acertos e a previsão de amanhã. */
export function SessionSummary({ summary }: { summary: Summary }) {
  const { done_reviews, done_new, answers_today, correct_today, goal } = summary;
  const tomorrow = `amanhã: ~${String(tomorrowCards(summary))}`;

  return (
    <div className="mx-auto flex w-full max-w-140 flex-col items-center gap-5 text-center">
      <span
        aria-hidden="true"
        className="bg-streak-soft text-streak flex size-33 items-center justify-center rounded-full"
      >
        <FlameIcon className="size-18" />
      </span>
      <Headline done={done_reviews + done_new} />
      <ul className="flex w-full gap-2 lg:gap-3">
        <Stat value={String(done_reviews)} label={done_reviews === 1 ? "revisão" : "revisões"} />
        <Stat value={String(done_new)} label={done_new === 1 ? "novo" : "novos"} />
        {answers_today > 0 && (
          <Stat
            value={`${String(Math.round((100 * correct_today) / answers_today))}%`}
            label="acertos"
            accent
          />
        )}
      </ul>
      <div className="bg-card flex w-full items-center gap-3 rounded-xl border px-4 py-3.5 text-left">
        <span
          aria-hidden="true"
          className="bg-success-soft text-success-text flex size-10 shrink-0 items-center justify-center rounded-lg"
        >
          <CheckIcon className="size-5" />
        </span>
        <p>
          <span className="block text-[0.9375rem] font-bold">
            {goal.total > 0 && goal.remaining === 0 ? "Meta de hoje batida" : "Próxima revisão"}
          </span>
          <span className="text-muted-foreground block text-sm">
            {goal.total > 0 && `${String(goal.done)} de ${cards(goal.total)} · `}
            {tomorrow}
          </span>
        </p>
      </div>
      <div className="flex w-full flex-col gap-2.5 sm:flex-row-reverse sm:[&>*]:flex-1">
        <Link to="/" className={buttonVariants({ size: "lg" })}>
          Voltar ao início
        </Link>
        <Link to="/practice" className={buttonVariants({ variant: "outline", size: "lg" })}>
          Praticar frases
        </Link>
        {goal.beyond > 0 && <ContinueButton remaining={goal.beyond} variant="outline" />}
      </div>
    </div>
  );
}
