import { Link } from "@tanstack/react-router";

import { $api } from "@/api/client";
import { Button, buttonVariants } from "@/components/ui/button";

import { formatDate } from "./format";
import type { TermSort } from "./search-params";

export const PAGE_SIZE = 50;

interface TermListProps {
  q: string;
  sort: TermSort;
}

function occurrenceLabel(count: number): string {
  return count === 1 ? "1 ocorrência" : `${String(count)} ocorrências`;
}

export function TermList({ q, sort }: TermListProps) {
  const query = $api.useInfiniteQuery(
    "get",
    "/api/v1/terms",
    { params: { query: { q: q || undefined, sort, limit: PAGE_SIZE } } },
    {
      pageParamName: "offset",
      initialPageParam: 0,
      getNextPageParam: (lastPage, pages) => {
        const loaded = pages.reduce((sum, page) => sum + page.items.length, 0);
        return loaded < lastPage.total ? loaded : undefined;
      },
    },
  );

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

  const items = query.data.pages.flatMap((page) => page.items);
  if (items.length === 0) {
    return q ? (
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
    );
  }

  return (
    <div className="space-y-4">
      <ul className="divide-y">
        {items.map((item) => (
          <li key={item.id} className="flex items-baseline justify-between gap-4 py-3">
            <Link
              to="/terms/$termId"
              params={{ termId: item.id }}
              className="min-w-0 font-medium break-words hover:underline"
            >
              {item.text}
            </Link>
            <span className="text-muted-foreground shrink-0 text-right text-sm">
              {occurrenceLabel(item.occurrence_count)} · {formatDate(item.created_at)}
            </span>
          </li>
        ))}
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
