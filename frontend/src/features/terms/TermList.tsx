import { Link } from "@tanstack/react-router";
import { ListIcon, PlusIcon, SearchIcon, UploadIcon, XIcon } from "lucide-react";
import { toast } from "sonner";

import { $api } from "@/api/client";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { Notice } from "@/components/feedback/Notice";
import { ListSkeleton } from "@/components/feedback/skeletons";
import { Button, buttonVariants } from "@/components/ui/button";
import { LIMIT_DESCRIPTIONS, LIMIT_TITLES } from "@/features/ai-usage/limit-messages";
import { toastRequestError } from "@/features/ai-usage/toast-error";
import { isProcessing, POLL_INTERVAL_MS } from "@/features/enrichment/polling";
import { useReprocessFailed } from "@/features/enrichment/useEnrichmentMutations";
import { useIsDesktop, useIsWide } from "@/lib/useIsDesktop";
import { cn } from "@/lib/utils";

import { hasChip } from "./filters";
import type { TermListSearch } from "./search-params";
import { FilterChips, SortSelect, TermSearch } from "./TermListToolbar";
import { TermPreview } from "./TermPreview";
import { TermRows } from "./TermRows";
import { TermTable } from "./TermTable";

export const PAGE_SIZE = 50;

type TermListProps = TermListSearch & {
  onSearchChange: (change: Partial<TermListSearch>) => void;
};

function termsLabel(count: number): string {
  return count === 1 ? "1 termo" : `${String(count)} termos`;
}

function requeuedMessage(count: number): string {
  return count === 1
    ? "1 termo reenviado para processamento."
    : `${String(count)} termos reenviados para processamento.`;
}

function failedTitle(count: number): string {
  return count === 1
    ? "1 termo não pôde ser preparado"
    : `${String(count)} termos não puderam ser preparados`;
}

/** Tela Termos: busca, filtros, lista (celular) ou tabela com painel (desktop). */
export function TermList({
  q: rawQ,
  sort,
  status,
  mastery,
  selected,
  onSearchChange,
}: TermListProps) {
  const q = rawQ.trim();
  const isDesktop = useIsDesktop();
  const isWide = useIsWide();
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
  const counts = $api.useQuery("get", "/api/v1/terms/counts", undefined, {
    refetchInterval: (current) =>
      (current.state.data?.processing ?? 0) > 0 ? POLL_INTERVAL_MS : false,
  }).data;
  const reprocessFailed = useReprocessFailed();

  const pages = query.data?.pages;
  const items = pages?.flatMap((page) => page.items) ?? [];
  // Contagem e limite valem para o usuário todo; a última página carregada é a mais recente.
  const summary = pages?.[pages.length - 1];
  const failedCount = summary?.failed_count ?? 0;
  // O aviso só interessa com termo esperando na fila.
  const block = items.some((item) => isProcessing(item.status)) ? summary?.ai_block : null;
  const filtered = status !== "all" || mastery !== "all";
  const noTerms = summary !== undefined && items.length === 0 && q === "" && !filtered;
  // Só o título: sem termos ou com falha na lista inteira. Com busca ou filtro, os controles ficam.
  const bare = noTerms || (query.isError && q === "" && !filtered);
  // Excluído ou fora do filtro: o painel volta para o primeiro da lista.
  const current = items.some((item) => item.id === selected) ? selected : items[0]?.id;

  function handleReprocessFailed() {
    reprocessFailed.mutate(
      {},
      {
        onSuccess: (data) => {
          toast.success(requeuedMessage(data.requeued));
        },
        onError: toastRequestError,
      },
    );
  }

  function clearFilters() {
    onSearchChange({ status: "all", mastery: "all" });
  }

  const total =
    summary === undefined
      ? ""
      : summary.total === 0
        ? "Nenhum resultado"
        : termsLabel(summary.total);
  const search = (
    <TermSearch
      q={rawQ}
      onQChange={(next) => {
        onSearchChange({ q: next });
      }}
      className={isDesktop ? "ml-auto w-75 max-w-full" : undefined}
    />
  );
  const sortSelect = (
    <SortSelect
      sort={sort}
      onSortChange={(next) => {
        onSearchChange({ sort: next });
      }}
      className={isDesktop ? "ml-auto" : undefined}
    />
  );
  const showAll = !hasChip({ status, mastery }) && (
    <button
      type="button"
      className="text-primary relative h-9 shrink-0 text-sm font-bold underline underline-offset-2 after:absolute after:-inset-1"
      onClick={clearFilters}
    >
      Ver todos
    </button>
  );
  const chips = (
    <FilterChips status={status} mastery={mastery} counts={counts} onChange={onSearchChange} />
  );

  function results() {
    if (query.isPending) return <ListSkeleton />;
    if (query.isError) {
      return (
        <ErrorState
          what="os termos"
          inline={!bare}
          onRetry={() => {
            void query.refetch();
          }}
        />
      );
    }
    if (items.length === 0) {
      if (noTerms) {
        return (
          <EmptyState
            icon={ListIcon}
            title="Seu vocabulário começa aqui"
            description="Anote palavras e expressões que você encontrar em séries, músicas ou no trabalho."
            actions={
              <>
                <Link to="/capture" className={buttonVariants({ size: "lg" })}>
                  <PlusIcon aria-hidden="true" />
                  Adicionar termo
                </Link>
                <Link to="/import" className={buttonVariants({ variant: "outline", size: "lg" })}>
                  <UploadIcon aria-hidden="true" className="text-primary" />
                  Importar uma lista
                </Link>
              </>
            }
          />
        );
      }
      if (q === "") {
        return (
          <EmptyState
            icon={SearchIcon}
            badge={XIcon}
            tone="muted"
            inline
            title="Nenhum termo neste filtro"
            actions={
              <Button size="lg" variant="outline" onClick={clearFilters}>
                Ver todos
              </Button>
            }
          />
        );
      }
      if (filtered) {
        // O termo pode existir fora do filtro: oferecer "Adicionar" aqui levaria a recapturá-lo.
        return (
          <EmptyState
            icon={SearchIcon}
            badge={XIcon}
            tone="muted"
            inline
            title={<span className="wrap-anywhere">Nenhum termo com “{q}” neste filtro</span>}
            description="A busca está restrita ao filtro escolhido."
            actions={
              <>
                <Button size="lg" onClick={clearFilters}>
                  Ver todos
                </Button>
                <Button
                  size="lg"
                  variant="outline"
                  onClick={() => {
                    onSearchChange({ q: "" });
                  }}
                >
                  Limpar busca
                </Button>
              </>
            }
          />
        );
      }
      return (
        <EmptyState
          icon={SearchIcon}
          badge={XIcon}
          tone="muted"
          inline
          title={<span className="wrap-anywhere">Nenhum termo com “{q}”</span>}
          description="Confira a grafia, limpe a busca ou adicione esse termo agora."
          actions={
            <>
              <Link
                to="/capture"
                search={{ term: q }}
                className={buttonVariants({
                  size: "lg",
                  className: "h-auto min-h-13 py-2 whitespace-normal",
                })}
              >
                <PlusIcon aria-hidden="true" />
                <span className="min-w-0 wrap-anywhere">Adicionar “{q}”</span>
              </Link>
              <Button
                size="lg"
                variant="outline"
                onClick={() => {
                  onSearchChange({ q: "" });
                }}
              >
                Limpar busca
              </Button>
            </>
          }
        />
      );
    }
    return isDesktop ? (
      <TermTable
        block={block}
        items={items}
        selected={isWide ? current : undefined}
        linkTo={(id) =>
          isWide
            ? {
                to: "/terms",
                search: { q: rawQ, sort, status, mastery, selected: id },
                replace: true,
                // Sem isso o router volta ao topo e a linha clicada sai da vista.
                resetScroll: false,
              }
            : { to: "/terms/$termId", params: { termId: id } }
        }
      />
    ) : (
      <TermRows items={items} block={block} />
    );
  }

  const content = (
    <section className={cn("flex flex-col", isDesktop && "gap-3.5")}>
      {isDesktop ? (
        <>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="font-heading text-[1.75rem] font-bold">Termos</h1>
            {!bare && (
              <>
                <span className="text-muted-foreground">{total}</span>
                {search}
              </>
            )}
          </div>
          {!bare && (
            <div className="flex flex-wrap items-center gap-2">
              {chips}
              {showAll}
              {sortSelect}
            </div>
          )}
        </>
      ) : (
        <>
          <div className="flex min-h-11 items-center justify-between gap-2">
            <h1 className="font-heading text-[1.625rem] font-bold">Termos</h1>
            {!bare && (
              <Link
                to="/import"
                className={buttonVariants({
                  variant: "outline",
                  className:
                    "relative h-10 gap-1.5 rounded-[0.75rem] px-3 after:absolute after:-inset-0.5",
                })}
              >
                <UploadIcon aria-hidden="true" className="text-primary size-4.5" />
                Importar
              </Link>
            )}
          </div>
          {!bare && (
            <div className="mt-3 mb-1 flex flex-col gap-2.5">
              {search}
              <div className="-my-1 -mr-4 flex [scrollbar-width:none] gap-2 overflow-x-auto py-1 pr-4">
                {chips}
              </div>
              <div className="text-muted-foreground flex items-center justify-between gap-3 text-sm">
                <span>{total}</span>
                <span className="flex items-center gap-4">
                  {showAll}
                  {sortSelect}
                </span>
              </div>
            </div>
          )}
        </>
      )}

      {(block != null || failedCount > 0) && (
        <div className={cn("flex flex-col gap-2", !isDesktop && "my-2.5")}>
          {block && (
            <Notice
              tone="warning"
              title={LIMIT_TITLES[block]}
              description={LIMIT_DESCRIPTIONS.terms[block]}
              action={
                block === "daily_limit" ? (
                  <Link
                    to="/settings"
                    hash="ai"
                    className={buttonVariants({
                      variant: "ghost",
                      className: "bg-card rounded-[0.75rem] px-3.5",
                    })}
                  >
                    Ver uso
                  </Link>
                ) : undefined
              }
            />
          )}
          {failedCount > 0 && (
            <Notice
              tone="danger"
              title={failedTitle(failedCount)}
              description="Costuma ser instabilidade da IA."
              action={
                <Button
                  variant="ghost"
                  className="bg-card rounded-[0.75rem] px-3.5"
                  disabled={reprocessFailed.isPending}
                  onClick={handleReprocessFailed}
                >
                  Tentar de novo
                </Button>
              }
            />
          )}
        </div>
      )}

      {results()}

      {query.hasNextPage && (
        <Button
          variant="outline"
          className="mt-3 w-full"
          disabled={query.isFetchingNextPage}
          onClick={() => {
            void query.fetchNextPage();
          }}
        >
          Carregar mais
        </Button>
      )}
    </section>
  );

  if (!isWide) return content;
  return (
    <div className="flex min-h-dvh items-stretch">
      <div className="min-w-0 flex-1 px-7 py-6">{content}</div>
      {current && <TermPreview key={current} termId={current} block={block} />}
    </div>
  );
}
