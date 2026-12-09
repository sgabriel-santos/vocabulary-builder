import { Link } from "@tanstack/react-router";

import { $api } from "@/api/client";
import type { components } from "@/api/schema";
import { Button, buttonVariants } from "@/components/ui/button";
import { formatDate } from "@/features/terms/format";

import { NATURALNESS_LABELS } from "./labels";

type RoundSummary = components["schemas"]["RoundSummaryOut"];

export const ROUNDS_PAGE_SIZE = 20;

function attemptLabel(count: number): string {
  return count === 1 ? "1 tentativa" : `${String(count)} tentativas`;
}

function RoundItem({ round }: { round: RoundSummary }) {
  return (
    <Link
      to="/practice/rounds/$roundId"
      params={{ roundId: round.id }}
      className="hover:bg-muted/50 block space-y-1 rounded-md px-2 py-3"
    >
      <p className="text-muted-foreground text-sm">
        {formatDate(round.created_at, { withTime: true })} · {attemptLabel(round.attempt_count)}
      </p>
      <p className="font-medium break-words">{round.terms.map((term) => term.text).join(" · ")}</p>
      <p className="break-words">{round.last_attempt.text}</p>
      <p className="text-muted-foreground text-sm">
        {NATURALNESS_LABELS[round.last_attempt.naturalness]}
      </p>
    </Link>
  );
}

interface RoundListProps {
  page: number;
  onPageChange: (page: number) => void;
}

/** RF-014: rodadas da mais recente para a mais antiga, paginadas por `?page`. */
export function RoundList({ page, onPageChange }: RoundListProps) {
  const query = $api.useQuery("get", "/api/v1/practice/rounds", {
    params: { query: { limit: ROUNDS_PAGE_SIZE, offset: (page - 1) * ROUNDS_PAGE_SIZE } },
  });

  if (query.isPending) {
    return <p className="text-muted-foreground">Carregando…</p>;
  }
  if (query.isError) {
    return (
      <div role="alert" className="space-y-2">
        <p className="text-destructive">Não foi possível carregar o histórico.</p>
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

  const { items, total } = query.data;
  const pageCount = Math.max(1, Math.ceil(total / ROUNDS_PAGE_SIZE));

  if (total === 0) {
    return (
      <div className="space-y-3">
        <p className="text-muted-foreground">Você ainda não praticou.</p>
        <Link to="/practice" className={buttonVariants()}>
          Praticar
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {items.length === 0 ? (
        <p className="text-muted-foreground">Nenhuma rodada nesta página.</p>
      ) : (
        <ul className="divide-y">
          {items.map((round) => (
            <li key={round.id}>
              <RoundItem round={round} />
            </li>
          ))}
        </ul>
      )}
      {pageCount > 1 && (
        <nav aria-label="Páginas" className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={page <= 1}
            onClick={() => {
              onPageChange(Math.min(page - 1, pageCount));
            }}
          >
            Anterior
          </Button>
          <span className="text-sm">
            Página {Math.min(page, pageCount)} de {pageCount}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={page >= pageCount}
            onClick={() => {
              onPageChange(page + 1);
            }}
          >
            Próxima
          </Button>
        </nav>
      )}
    </div>
  );
}
