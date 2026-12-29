import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, type LinkProps } from "@tanstack/react-router";
import { CheckIcon, ChevronRightIcon, type LucideIcon, RefreshCw, UploadIcon } from "lucide-react";
import { useEffect } from "react";

import { $api } from "@/api/client";
import type { components } from "@/api/schema";
import { ConnectionNotice } from "@/components/feedback/ConnectionNotice";
import { CardSkeleton } from "@/components/feedback/skeletons";
import { PencilIcon } from "@/components/icons";
import { Button, buttonVariants } from "@/components/ui/button";
import { loadTermCount } from "@/features/practice/term-count";
import { GoalBar } from "@/features/progress/GoalBar";
import { progressQueryOptions } from "@/features/progress/queries";
import { StreakCard } from "@/features/progress/StreakCard";
import { ContinueButton } from "@/features/review/ContinueButton";
import { cards, tomorrowCards } from "@/features/review/forecast";
import { reviewSessionQueryOptions, SESSION_KEY } from "@/features/review/session-query";
import { useIsDesktop } from "@/lib/useIsDesktop";
import { cn } from "@/lib/utils";

import { FirstSteps } from "./FirstSteps";
import { VocabularyCounts } from "./VocabularyCounts";

type Summary = components["schemas"]["SessionSummarySchema"];

const POLL_MS = 3000;

/** Um aviso só para as consultas que falharam. */
function LoadFailure({ onRetry, className }: { onRetry: () => void; className?: string }) {
  const offline = !navigator.onLine;
  return (
    <section
      className={cn(
        "bg-card flex min-w-0 flex-col gap-3 rounded-xl border p-4 lg:justify-between lg:gap-5 lg:px-6 lg:py-5.5",
        className,
      )}
    >
      <ConnectionNotice
        offline={offline}
        text={`Parte das informações não carregou. ${
          offline
            ? "Quando a conexão voltar, elas aparecem sozinhas."
            : "Espere alguns segundos e tente de novo."
        }`}
      />
      <Button
        variant="outline"
        className="text-primary-strong font-heading gap-2 border-2 text-[0.9375rem]"
        onClick={onRetry}
      >
        <RefreshCw aria-hidden="true" className="size-4.5" strokeWidth={2.4} />
        Tentar de novo
      </Button>
    </section>
  );
}

function Shortcut({
  to,
  icon: Icon,
  title,
  text,
}: {
  to: LinkProps["to"];
  icon: LucideIcon;
  title: string;
  text: string;
}) {
  return (
    <Link
      to={to}
      className="bg-card hover:bg-muted focus-visible:ring-ring flex flex-1 items-center gap-3 rounded-xl border px-3.5 py-3 outline-none focus-visible:ring-3"
    >
      <span
        aria-hidden="true"
        className="bg-secondary text-primary flex size-10 shrink-0 items-center justify-center rounded-[0.75rem]"
      >
        <Icon className="size-5" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-[0.9375rem] font-bold">{title}</span>{" "}
        <span className="text-muted-foreground block text-sm">{text}</span>
      </span>
      <ChevronRightIcon aria-hidden="true" className="text-muted-foreground size-5 shrink-0" />
    </Link>
  );
}

/** Meta do dia e ação principal (FRD §6.2; blueprint §5.4). */
function Goal({ summary }: { summary: Summary }) {
  const isDesktop = useIsDesktop();
  const { done, total, remaining, beyond } = summary.goal;
  const status = (title: string) => (
    <p className="flex items-center gap-2 text-[0.9375rem]">
      <CheckIcon aria-hidden="true" className="text-success-text size-5 shrink-0" strokeWidth={3} />
      <span>
        <b>{title}</b> <span>Amanhã: cerca de {cards(tomorrowCards(summary))}</span>
      </span>
    </p>
  );

  let action;
  if (remaining > 0) {
    action = (
      <Link to="/review" className={buttonVariants({ size: "lg" })}>
        Revisar · {cards(remaining)}
      </Link>
    );
  } else if (beyond > 0) {
    action = (
      <>
        {status("Limite de hoje atingido.")}
        <ContinueButton remaining={beyond} />
      </>
    );
  } else {
    action = (
      <>
        {status("Tudo em dia.")}
        <Link to="/practice" className={buttonVariants({ size: "lg" })}>
          <PencilIcon aria-hidden="true" />
          Praticar com {loadTermCount()} termos
        </Link>
      </>
    );
  }

  return (
    <section
      aria-label="Meta de hoje"
      className="lg:bg-card flex min-w-0 flex-col gap-3.5 lg:justify-between lg:gap-5 lg:rounded-xl lg:border lg:px-6 lg:py-5.5"
    >
      <GoalBar done={done} total={total} large={isDesktop} />
      <div className="flex flex-col gap-3">{action}</div>
    </section>
  );
}

/** Início (RF-006, RF-007): três consultas independentes e um aviso só para as que falharem. */
export function HomeScreen() {
  const isDesktop = useIsDesktop();
  const queryClient = useQueryClient();
  const progress = useQuery(progressQueryOptions());
  const counts = $api.useQuery("get", "/api/v1/terms/counts", undefined, {
    // Os primeiros cartões aparecem sozinhos enquanto o worker prepara os termos.
    refetchInterval: (query) => {
      const data = queryClient.getQueryData<{ summary: Summary }>(
        reviewSessionQueryOptions().queryKey,
      );
      return data?.summary.has_any_card === false && (query.state.data?.processing ?? 0) > 0
        ? POLL_MS
        : false;
    },
  });
  const processing = counts.data?.processing ?? 0;
  const session = useQuery({
    ...reviewSessionQueryOptions(),
    refetchInterval: (query) =>
      query.state.data?.summary.has_any_card === false && processing > 0 ? POLL_MS : false,
  });

  // O último preparo pode terminar depois da última consulta da sessão.
  const total = counts.data?.total ?? 0;
  useEffect(() => {
    if (total > 0 && processing === 0) {
      const data = queryClient.getQueryData<{ summary: Summary }>(
        reviewSessionQueryOptions().queryKey,
      );
      if (data?.summary.has_any_card === false) {
        void queryClient.invalidateQueries({ queryKey: SESSION_KEY });
      }
    }
  }, [total, processing, queryClient]);

  // `isLoadingError`: com dados de antes na tela, a falha ao atualizar não aparece.
  const failed = [progress, counts, session].filter((query) => query.isLoadingError);
  const failure = (className?: string) => (
    <LoadFailure
      className={className}
      onRetry={() => {
        for (const query of failed) void query.refetch();
      }}
    />
  );

  let streak;
  if (progress.data) {
    streak = <StreakCard progress={progress.data} />;
  } else if (progress.isLoadingError) {
    streak = failure(session.isLoadingError ? "lg:col-span-2" : undefined);
  } else {
    streak = <CardSkeleton />;
  }

  const summary = session.data?.summary;
  const noTerms = counts.data?.total === 0;
  const loading = session.isPending || counts.isPending;

  let goal = null;
  if (session.isLoadingError) {
    if (!progress.isLoadingError) goal = failure();
  } else if (loading) {
    goal = <CardSkeleton />;
  } else if (summary?.has_any_card) {
    goal = <Goal summary={summary} />;
  } else if (counts.data) {
    goal = (
      <section className="bg-card flex flex-col items-center gap-3 rounded-xl border p-5 text-center">
        <h2 className="font-heading text-[1.375rem] leading-tight font-bold">
          Preparando seus primeiros cartões
        </h2>
        <p className="text-muted-foreground text-sm">
          Os termos viram cartões assim que a IA termina de prepará-los.
        </p>
        <Link to="/terms" className={buttonVariants({ size: "lg" })}>
          Ver termos
        </Link>
      </section>
    );
  }

  const count = loadTermCount();
  // Em dia, o botão principal já leva à prática.
  const upToDate =
    summary?.has_any_card === true && summary.goal.remaining === 0 && summary.goal.beyond === 0;

  return (
    <div className="flex flex-col gap-3.5 lg:gap-6">
      <h1 className={isDesktop ? "font-heading text-[1.75rem] leading-tight font-bold" : "sr-only"}>
        Início
      </h1>
      {noTerms ? (
        <>
          <FirstSteps />
          {streak}
        </>
      ) : (
        <>
          <div className="flex flex-col gap-3.5 lg:grid lg:grid-cols-[380fr_320fr] lg:gap-5">
            {streak}
            {goal}
          </div>
          {!isDesktop && !upToDate && summary?.has_any_card && (
            <Shortcut
              to="/practice"
              icon={PencilIcon}
              title="Praticar"
              text={`Escreva frases com ${String(count)} termos`}
            />
          )}
          {counts.data ? (
            <VocabularyCounts counts={counts.data} />
          ) : (
            counts.isLoadingError && failed.length === 1 && failure()
          )}
          {isDesktop && (
            <div className="flex gap-3">
              <Shortcut
                to="/practice"
                icon={PencilIcon}
                title="Praticar"
                text={`Escreva frases com ${String(count)} termos`}
              />
              <Shortcut
                to="/import"
                icon={UploadIcon}
                title="Importar lista"
                text="Cole vários termos de uma vez"
              />
            </div>
          )}
        </>
      )}
    </div>
  );
}
