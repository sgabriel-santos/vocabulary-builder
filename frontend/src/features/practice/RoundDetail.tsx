import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { toast } from "sonner";

import { $api, ApiError } from "@/api/client";
import type { components } from "@/api/schema";
import { Button, buttonVariants } from "@/components/ui/button";
import { ConfirmDialog } from "@/features/terms/ConfirmDialog";
import {
  extractApiError,
  GENERIC_ERROR_MESSAGE,
  messageFor,
} from "@/features/terms/error-messages";
import { formatDate } from "@/features/terms/format";

import { EvaluationView } from "./EvaluationView";
import { RecordingPlayButton } from "./RecordingPlayButton";
import { useDeleteRound } from "./useDeleteRound";
import { useSuggestedAudioPolling } from "./useSuggestedAudioPolling";

type Attempt = components["schemas"]["AttemptOut"];
type RoundTerm = components["schemas"]["RoundTermOut"];

export const DELETE_ROUND_TITLE = "Excluir esta rodada e suas gravações?";

function RoundTerms({ terms }: { terms: RoundTerm[] }) {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1">
      {terms.map((term) => (
        <li key={term.position} className="font-medium break-words">
          {/* Termo excluído depois da rodada: só o texto (RN-014). */}
          {term.term_id === null ? (
            term.text
          ) : (
            <Link
              to="/terms/$termId"
              params={{ termId: term.term_id }}
              className="underline underline-offset-4"
            >
              {term.text}
            </Link>
          )}
        </li>
      ))}
    </ul>
  );
}

/** Tentativa só de leitura (RF-015): sem envio nem gravação, só ouvir. */
function AttemptItem({
  roundId,
  attempt,
  number,
}: {
  roundId: string;
  attempt: Attempt;
  number: number;
}) {
  const suggested = useSuggestedAudioPolling(roundId, attempt);
  return (
    <article aria-label={`Tentativa ${String(number)}`} className="space-y-4 border-t pt-4">
      <div className="space-y-1">
        <h2 className="font-semibold">
          Tentativa {number}{" "}
          <span className="text-muted-foreground text-sm font-normal">
            · {formatDate(attempt.created_at, { withTime: true })}
          </span>
        </h2>
        <p className="break-words whitespace-pre-wrap">{attempt.text}</p>
      </div>
      <EvaluationView
        evaluation={attempt.evaluation}
        suggestedAudio={suggested.audio}
        onAudioRefresh={suggested.refresh}
        recordingSlot={
          attempt.recording && <RecordingPlayButton recordingId={attempt.recording.recording_id} />
        }
      />
    </article>
  );
}

/** RF-015 e RF-017: termos, tentativas em ordem e exclusão da rodada. */
export function RoundDetail({ roundId }: { roundId: string }) {
  const query = $api.useQuery("get", "/api/v1/practice/rounds/{round_id}", {
    params: { path: { round_id: roundId } },
  });
  const [confirming, setConfirming] = useState(false);
  const remove = useDeleteRound(roundId);

  if (query.isPending) {
    return <p className="text-muted-foreground">Carregando…</p>;
  }
  if (query.isError) {
    if (query.error instanceof ApiError && query.error.status === 404) {
      return (
        <div className="space-y-3">
          <p>Rodada não encontrada.</p>
          <Link to="/practice/history" className={buttonVariants({ variant: "outline" })}>
            Voltar para o histórico
          </Link>
        </div>
      );
    }
    return (
      <div role="alert" className="space-y-2">
        <p className="text-destructive">Não foi possível carregar a rodada.</p>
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

  const round = query.data;

  function handleDelete() {
    remove.mutate(
      { params: { path: { round_id: roundId } } },
      {
        onError: (error) => {
          setConfirming(false);
          const apiError = extractApiError(error);
          toast.error(apiError ? messageFor(apiError) : GENERIC_ERROR_MESSAGE);
        },
      },
    );
  }

  return (
    <div className="space-y-6">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="mr-auto text-2xl font-semibold">Rodada</h1>
          <Link to="/practice/history" className={buttonVariants({ variant: "ghost", size: "sm" })}>
            Histórico
          </Link>
        </div>
        <p className="text-muted-foreground text-sm">
          {formatDate(round.created_at, { withTime: true })}
        </p>
        <RoundTerms terms={round.terms} />
        <Button
          variant="destructive"
          onClick={() => {
            setConfirming(true);
          }}
        >
          Excluir rodada
        </Button>
      </div>

      {round.attempts.map((attempt, index) => (
        <AttemptItem key={attempt.id} roundId={roundId} attempt={attempt} number={index + 1} />
      ))}

      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title={DELETE_ROUND_TITLE}
        pending={remove.isPending}
        onConfirm={handleDelete}
      />
    </div>
  );
}
