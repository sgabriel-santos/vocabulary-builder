import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { CheckIcon, TrophyIcon } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import type { components } from "@/api/schema";
import { FlameIcon } from "@/components/icons";
import { buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { progressQueryOptions } from "@/features/progress/queries";
import { days } from "@/features/progress/streak-text";
import { formatHour } from "@/features/reminders/format";
import { ReminderOfferPanel } from "@/features/reminders/ReminderOfferPanel";
import { useReminderOffer } from "@/features/reminders/useReminderOffer";
import { cn } from "@/lib/utils";

import { ContinueButton } from "./ContinueButton";
import { cards, tomorrowCards } from "./forecast";
import { animateSessionEnd } from "./session-end-animation";

type Summary = components["schemas"]["SessionSummarySchema"];

function Stat({ value, label, accent }: { value: string; label: string; accent?: boolean }) {
  return (
    <li className="bg-card flex-1 rounded-lg border px-1.5 py-3 lg:rounded-xl lg:px-2 lg:py-4.5">
      <span
        data-end="number"
        className={cn(
          "font-heading block text-2xl leading-tight font-bold lg:text-[2.125rem]",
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
function Headline() {
  // A nota acabou de mudar a ofensiva: o valor em cache é o de antes dela.
  const progress = useQuery({ ...progressQueryOptions(), refetchOnMount: "always" });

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
    <div className="flex flex-col gap-1.5 lg:gap-2">
      <h1 className="font-heading text-3xl leading-tight font-bold tracking-[-0.01em] lg:text-[2.625rem]">
        {streak > 0 ? `${days(streak)} de ofensiva!` : "Sessão concluída"}
      </h1>
      <p className="text-muted-foreground lg:text-lg">
        {streak > 0 && "Sessão concluída. "}Até amanhã.
      </p>
    </div>
  );
}

/** Fim da sessão (RF-010): o que foi feito hoje, os acertos e a previsão de amanhã. */
export function SessionSummary({
  summary,
  celebrate = false,
  onShown,
  busy = false,
}: {
  summary: Summary;
  /** A meta foi batida nesta visita e ainda não foi comemorada. Só o valor da montagem conta. */
  celebrate?: boolean;
  onShown?: (celebrated: boolean) => void;
  /** "Desfazer" em andamento: a oferta de lembretes não abre por cima. */
  busy?: boolean;
}) {
  const root = useRef<HTMLDivElement>(null);
  const headline = useRef<HTMLDivElement>(null);
  const [celebrated] = useState(celebrate);
  const shown = useRef(false);
  const reminder = useReminderOffer({ celebrated, paused: busy });

  useEffect(() => {
    if (!shown.current) {
      shown.current = true;
      onShown?.(celebrated);
    }
  }, [celebrated, onShown]);
  useEffect(
    () => (root.current ? animateSessionEnd(root.current, celebrated) : undefined),
    [celebrated],
  );

  const { done_reviews, done_new, answers_today, correct_today, goal } = summary;
  const tomorrow = `amanhã: ~${String(tomorrowCards(summary))}`;

  return (
    <div
      ref={root}
      className="mx-auto flex w-full max-w-140 flex-col items-center gap-4.5 pb-14 text-center lg:gap-6 lg:pb-0"
    >
      <span
        aria-hidden="true"
        data-end="badge"
        className="bg-streak-soft text-streak relative flex size-33 items-center justify-center rounded-full"
      >
        <span
          data-end="ring"
          className="border-coral absolute inset-0 rounded-full border-4 opacity-0"
        />
        <span data-end="flame" className="origin-[50%_90%]">
          <FlameIcon className="size-19 fill-[#ffb199]" strokeWidth={1.8} />
        </span>
        <span className="bg-coral absolute top-2 right-0.5 size-3 rounded-full" />
        <span className="bg-primary absolute bottom-3.5 -left-1 size-2.25 rounded-full" />
        <span className="bg-highlight absolute top-7.5 left-1 size-1.75 rotate-20 rounded-[2px]" />
      </span>
      {/* Sem filhos focáveis: o diálogo focaria o primeiro deles, e não o título. */}
      <div ref={headline} tabIndex={-1} className="outline-none">
        <Headline />
      </div>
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
          data-end="trophy"
          className="bg-success-soft text-success-text flex size-10 shrink-0 items-center justify-center rounded-[0.75rem]"
        >
          <TrophyIcon className="size-5.5" />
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
      {reminder.confirmedTime && (
        <p
          role="status"
          className="bg-success-soft text-success-text flex w-full items-center gap-2.5 rounded-[0.875rem] px-3.5 py-3 text-left text-sm"
        >
          <CheckIcon aria-hidden="true" className="size-5 shrink-0" />
          <span>
            <b>Combinado!</b> Amanhã às {formatHour(reminder.confirmedTime)}, se você ainda não
            tiver estudado.
          </span>
        </p>
      )}
      {goal.beyond > 0 && (
        <div className="flex w-full flex-col">
          <ContinueButton
            remaining={goal.beyond}
            variant="outline"
            onClick={reminder.intercept({ to: "/review", search: { extend: true } })}
          />
        </div>
      )}
      {/* No celular, na mesma faixa em que ficavam as notas. */}
      <div className="max-lg:bg-card flex w-full flex-col gap-2.5 max-lg:fixed max-lg:inset-x-0 max-lg:bottom-0 max-lg:z-10 max-lg:border-t max-lg:px-4 max-lg:pt-3.5 max-lg:pb-[calc(1.125rem+env(safe-area-inset-bottom))] lg:mt-2 lg:flex-row-reverse lg:gap-3 lg:[&>*]:flex-1">
        <Link
          to="/"
          onClick={reminder.intercept({ to: "/" })}
          className={buttonVariants({ size: "lg" })}
        >
          Voltar ao início
        </Link>
        <Link
          to="/practice"
          onClick={reminder.intercept({ to: "/practice" })}
          className={buttonVariants({ variant: "outline", size: "lg" })}
        >
          Praticar frases
        </Link>
      </div>
      {reminder.offer && (
        <ReminderOfferPanel
          open={reminder.open}
          kind={reminder.offer.kind}
          time={reminder.offer.time}
          streak={reminder.offer.streak}
          waiting={reminder.waiting}
          failed={reminder.failed}
          returnFocus={headline}
          onAccept={() => {
            reminder.accept();
          }}
          onDismiss={reminder.dismiss}
        />
      )}
    </div>
  );
}
