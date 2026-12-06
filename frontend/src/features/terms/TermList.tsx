import { Link } from "@tanstack/react-router";
import { toast } from "sonner";

import { $api } from "@/api/client";
import { Button, buttonVariants } from "@/components/ui/button";
import { TERM_TYPE_LABELS } from "@/features/enrichment/labels";
import { isProcessing, POLL_INTERVAL_MS } from "@/features/enrichment/polling";
import { StatusBadges } from "@/features/enrichment/StatusBadge";
import { useReprocessFailed } from "@/features/enrichment/useEnrichmentMutations";
import { MasteryBadge } from "@/features/review/MasteryBadge";
import { StrengthBars } from "@/features/review/StrengthBars";

import { extractApiError, GENERIC_ERROR_MESSAGE, messageFor } from "./error-messages";
import { formatDate } from "./format";
import type { MasteryFilter, TermSort, TermStatusFilter } from "./search-params";

export const PAGE_SIZE = 50;

interface TermListProps {
  q: string;
  sort: TermSort;
  status: TermStatusFilter;
  mastery: MasteryFilter;
}

function occurrenceLabel(count: number): string {
  return count === 1 ? "1 ocorrência" : `${String(count)} ocorrências`;
}

function requeuedMessage(count: number): string {
  return count === 1
    ? "1 termo reenviado para processamento."
    : `${String(count)} termos reenviados para processamento.`;
}

export function TermList({ q, sort, status, mastery }: TermListProps) {
  const query = $api.useInfiniteQuery(
    "get",
    "/api/v1/terms",
    {
      params: {
        query: {
          q: q || undefined,
          sort,
          status: status === "all" ? undefined : status,
          mastery: mastery === "all" ? undefined : mastery,
          limit: PAGE_SIZE,
        },
      },
    },
    {
      pageParamName: "offset",
      initialPageParam: 0,
      getNextPageParam: (lastPage, pages) => {
        const loaded = pages.reduce((sum, page) => sum + page.items.length, 0);
        return loaded < lastPage.total ? loaded : undefined;
      },
      refetchInterval: (current) =>
        current.state.data?.pages.some((page) =>
          page.items.some((item) => isProcessing(item.status)),
        )
          ? POLL_INTERVAL_MS
          : false,
    },
  );
  const reprocessFailed = useReprocessFailed();

  if (query.isPending) {
    return <p className="text-muted-foreground">Carregando…</p>;
  }
  if (query.isError) {
    return (
      <div role="alert" className="space-y-2">
        <p className="text-destructive">Não foi possível carregar os termos.</p>
        <Button
          variant="outline"
          size="sm"
          onClick={() => {
            void query.refetch();
          }}
        >
          Tentar novamente
        </Button>
      </div>
    );
  }

  const pages = query.data.pages;
  const items = pages.flatMap((page) => page.items);
  // Contagem e limite valem para o usuário todo; a última página carregada é a mais recente.
  const summary = pages[pages.length - 1];
  const failedCount = summary?.failed_count ?? 0;
  const limitReached =
    (summary?.daily_limit_reached ?? false) && items.some((item) => isProcessing(item.status));

  function handleReprocessFailed() {
    reprocessFailed.mutate(
      {},
      {
        onSuccess: (data) => {
          toast.success(requeuedMessage(data.requeued));
        },
        onError: (error) => {
          const apiError = extractApiError(error);
          toast.error(apiError ? messageFor(apiError) : GENERIC_ERROR_MESSAGE);
        },
      },
    );
  }

  const header = (limitReached || failedCount > 0) && (
    <div className="space-y-2">
      {limitReached && (
        <p role="status" className="bg-muted rounded-md px-3 py-2 text-sm">
          Limite diário atingido; os termos restantes serão processados amanhã.
        </p>
      )}
      {failedCount > 0 && (
        <Button
          variant="outline"
          size="sm"
          disabled={reprocessFailed.isPending}
          onClick={handleReprocessFailed}
        >
          Reprocessar com falha ({failedCount})
        </Button>
      )}
    </div>
  );

  if (items.length === 0) {
    const filtered = q !== "" || status !== "all" || mastery !== "all";
    return (
      <div className="space-y-4">
        {header}
        {filtered ? (
          <p className="text-muted-foreground">Nenhum termo encontrado.</p>
        ) : (
          <div className="space-y-3">
            <p className="text-muted-foreground">Você ainda não tem termos.</p>
            <div className="flex gap-2">
              <Link to="/capture" className={buttonVariants()}>
                Capturar termo
              </Link>
              <Link to="/import" className={buttonVariants({ variant: "outline" })}>
                Importar lista
              </Link>
            </div>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {header}
      <ul className="divide-y">
        {items.map((item) => {
          const summaryParts = [
            item.term_type && TERM_TYPE_LABELS[item.term_type],
            item.main_translation,
          ].filter(Boolean);
          return (
            <li key={item.id} className="flex items-start justify-between gap-4 py-3">
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    to="/terms/$termId"
                    params={{ termId: item.id }}
                    className="min-w-0 font-medium break-words hover:underline"
                  >
                    {item.text}
                  </Link>
                  {item.review && (
                    <>
                      <MasteryBadge
                        mastery={item.review.mastery}
                        suspended={item.review.suspended}
                      />
                      <StrengthBars strength={item.review.strength} />
                    </>
                  )}
                  <StatusBadges status={item.status} mergePending={item.merge_pending} />
                </div>
                {summaryParts.length > 0 && (
                  <p className="text-muted-foreground text-sm break-words">
                    {summaryParts.join(" · ")}
                  </p>
                )}
              </div>
              <span className="text-muted-foreground shrink-0 text-right text-sm">
                {occurrenceLabel(item.occurrence_count)} · {formatDate(item.created_at)}
              </span>
            </li>
          );
        })}
      </ul>
      {query.hasNextPage && (
        <Button
          variant="outline"
          className="w-full"
          disabled={query.isFetchingNextPage}
          onClick={() => {
            void query.fetchNextPage();
          }}
        >
          {query.isFetchingNextPage ? "Carregando…" : "Carregar mais"}
        </Button>
      )}
    </div>
  );
}
