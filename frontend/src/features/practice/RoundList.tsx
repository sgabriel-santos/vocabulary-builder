import { Link } from "@tanstack/react-router";
import { ClockIcon } from "lucide-react";

import { $api } from "@/api/client";
import type { components } from "@/api/schema";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { ListSkeleton } from "@/components/feedback/skeletons";
import { PencilIcon } from "@/components/icons";
import { Button, buttonVariants } from "@/components/ui/button";

import { NaturalnessPill } from "./pills";
import { formatRoundDate } from "./round-date";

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
      className="bg-card hover:bg-muted/50 flex flex-col gap-1.5 rounded-xl border px-4 py-3.5 lg:px-5 lg:py-4.5"
    >
      <span className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-muted-foreground text-[0.8125rem]">
          {formatRoundDate(round.created_at)} · {attemptLabel(round.attempt_count)}
        </span>
        <NaturalnessPill naturalness={round.last_attempt.naturalness} />
      </span>
      <span className="font-bold break-words lg:text-lg">
        {round.terms.map((term) => term.text).join(" · ")}
      </span>
      <span className="text-muted-foreground line-clamp-2 text-[0.9375rem] leading-normal break-words">
        {round.last_attempt.text}
      </span>
    </Link>
  );
}

const PAGE_BUTTON_CLASS = "h-11 border-2 px-4 text-[0.9375rem]";

interface RoundListProps {
  page: number;
  onPageChange: (page: number) => void;
}

/** RF-014: rodadas da mais recente para a mais antiga, paginadas por `?page`. */
export function RoundList({ page, onPageChange }: RoundListProps) {
  const query = $api.useQuery("get", "/api/v1/practice/rounds", {
    params: { query: { limit: ROUNDS_PAGE_SIZE, offset: (page - 1) * ROUNDS_PAGE_SIZE } },
  });

  if (query.isPending) return <ListSkeleton rows={4} />;
  if (query.isError) {
    return (
      <ErrorState
        what="o histórico"
        onRetry={() => {
          void query.refetch();
        }}
      />
    );
  }

  const { items, total } = query.data;
  const pageCount = Math.max(1, Math.ceil(total / ROUNDS_PAGE_SIZE));

  if (total === 0) {
    return (
      <EmptyState
        icon={PencilIcon}
        badge={ClockIcon}
        title="Você ainda não praticou"
        description="As frases que você escrever ficam guardadas aqui, com a avaliação de cada uma."
        actions={
          <Link to="/practice" className={buttonVariants({ size: "lg" })}>
            <PencilIcon aria-hidden="true" />
            Praticar agora
          </Link>
        }
      />
    );
  }

  return (
    <div className="flex flex-col gap-3.5">
      {items.length === 0 ? (
        <p className="text-muted-foreground">Nenhuma rodada nesta página.</p>
      ) : (
        <ul className="flex flex-col gap-3.5 lg:gap-3">
          {items.map((round) => (
            <li key={round.id}>
              <RoundItem round={round} />
            </li>
          ))}
        </ul>
      )}
      {pageCount > 1 && (
        <nav aria-label="Páginas" className="flex items-center justify-center gap-3">
          <Button
            variant="outline"
            className={PAGE_BUTTON_CLASS}
            disabled={page <= 1}
            onClick={() => {
              onPageChange(Math.min(page - 1, pageCount));
            }}
          >
            Anterior
          </Button>
          <span className="text-muted-foreground text-sm">
            {Math.min(page, pageCount)} de {pageCount}
          </span>
          <Button
            variant="outline"
            className={PAGE_BUTTON_CLASS}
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
