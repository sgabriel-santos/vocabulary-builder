import { Link } from "@tanstack/react-router";
import { EllipsisIcon, SearchIcon, Trash2Icon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { $api, ApiError } from "@/api/client";
import type { components } from "@/api/schema";
import { EmptyState } from "@/components/feedback/EmptyState";
import { ErrorState } from "@/components/feedback/ErrorState";
import { DetailSkeleton } from "@/components/feedback/skeletons";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useIsDesktop } from "@/lib/useIsDesktop";
import { ConfirmDialog } from "@/features/terms/ConfirmDialog";
import {
  extractApiError,
  GENERIC_ERROR_MESSAGE,
  messageFor,
} from "@/features/terms/error-messages";
import { formatDate } from "@/features/terms/format";

import { EvaluationView } from "./EvaluationView";
import { RecordingPlayButton } from "./RecordingPlayButton";
import { formatTime } from "./round-date";
import { SentenceCard } from "./SentenceCard";
import { useDeleteRound } from "./useDeleteRound";
import { useSuggestedAudioPolling } from "./useSuggestedAudioPolling";

type Attempt = components["schemas"]["AttemptOut"];
type RoundTerm = components["schemas"]["RoundTermOut"];

export const DELETE_ROUND_TITLE = "Excluir esta rodada e suas gravações?";

const CHIP_CLASS = "block rounded-full px-3.5 py-2 text-[0.9375rem] font-bold break-words";

function RoundTerms({ terms }: { terms: RoundTerm[] }) {
  return (
    <ul className="flex flex-wrap gap-2">
      {terms.map((term) => (
        <li key={term.position}>
          {/* Termo excluído depois da rodada: só o texto (RN-014). */}
          {term.term_id === null ? (
            <span className={`bg-muted ${CHIP_CLASS}`}>{term.text}</span>
          ) : (
            <Link
              to="/terms/$termId"
              params={{ termId: term.term_id }}
              className={`bg-secondary text-primary ${CHIP_CLASS}`}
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
function AttemptPanel({
  roundId,
  attempt,
  roundDate,
}: {
  roundId: string;
  attempt: Attempt;
  roundDate: string;
}) {
  const suggested = useSuggestedAudioPolling(roundId, attempt);
  const day = formatDate(attempt.created_at);
  const time = formatTime(attempt.created_at);
  return (
    <EvaluationView
      termsCard
      columns
      evaluation={attempt.evaluation}
      suggestedAudio={suggested.audio}
      onAudioRefresh={suggested.refresh}
      recordingSlot={
        // A gravação é a leitura da versão sugerida, não da frase enviada (RF-012 da E5).
        attempt.recording && (
          <RecordingPlayButton
            recordingId={attempt.recording.recording_id}
            label="Ouvir sua gravação"
            className="h-11 border-2 px-3.5 font-bold"
          />
        )
      }
      sentence={
        <SentenceCard
          title={`Sua frase · ${day === roundDate ? time : `${day}, ${time}`}`}
          text={attempt.text}
        />
      }
    />
  );
}

/** A última tentativa é a que abre, e pode estar fora da área visível das abas. */
function scrollToEnd(list: HTMLElement | null) {
  if (list) list.scrollLeft = list.scrollWidth;
}

function Attempts({
  roundId,
  terms,
  attempts,
  roundDate,
}: {
  roundId: string;
  terms: RoundTerm[];
  attempts: Attempt[];
  roundDate: string;
}) {
  return (
    <Tabs defaultValue={attempts.at(-1)?.id} className="gap-3.5 lg:gap-4.5">
      <div className="flex flex-col gap-3.5 lg:flex-row lg:items-center lg:justify-between lg:gap-4">
        <RoundTerms terms={terms} />
        <TabsList
          ref={scrollToEnd}
          className="grid h-auto w-full auto-cols-[minmax(max-content,1fr)] grid-flow-col justify-start overflow-x-auto overflow-y-hidden rounded-[0.875rem] p-1 lg:w-fit lg:max-w-1/2 lg:shrink-0"
        >
          {attempts.map((attempt, index) => (
            <TabsTrigger
              key={attempt.id}
              value={attempt.id}
              className="data-active:bg-card rounded-[10px] px-3 text-[0.9375rem] font-bold lg:min-w-36.5"
            >
              Tentativa {index + 1}
            </TabsTrigger>
          ))}
        </TabsList>
      </div>
      {attempts.map((attempt) => (
        // Só o painel aberto é montado: o áudio pendente das outras tentativas não é consultado.
        <TabsContent key={attempt.id} value={attempt.id} className="text-base">
          <AttemptPanel roundId={roundId} attempt={attempt} roundDate={roundDate} />
        </TabsContent>
      ))}
    </Tabs>
  );
}

/** RF-021: termos, uma tentativa por vez e exclusão da rodada. */
export function RoundDetail({ roundId }: { roundId: string }) {
  const query = $api.useQuery("get", "/api/v1/practice/rounds/{round_id}", {
    params: { path: { round_id: roundId } },
  });
  const [confirming, setConfirming] = useState(false);
  const isDesktop = useIsDesktop();
  const remove = useDeleteRound(roundId);

  if (query.isPending) return <DetailSkeleton />;
  if (query.isError) {
    if (query.error instanceof ApiError && query.error.status === 404) {
      return (
        <EmptyState
          icon={SearchIcon}
          tone="muted"
          title="Rodada não encontrada."
          actions={
            <Link to="/practice/history" className={buttonVariants({ size: "lg" })}>
              Voltar para o histórico
            </Link>
          }
        />
      );
    }
    return (
      <ErrorState
        what="a rodada"
        onRetry={() => {
          void query.refetch();
        }}
      />
    );
  }

  const round = query.data;
  const roundDate = formatDate(round.created_at);
  const count = round.attempts.length;
  const when = `${roundDate} · ${count === 1 ? "1 tentativa" : `${String(count)} tentativas`}`;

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
    <div className="flex flex-col gap-3.5 lg:gap-4.5">
      <PageHeader
        title="Rodada"
        note={isDesktop ? when : undefined}
        backTo="/practice/history"
        desktopBack
        actions={
          <DropdownMenu>
            <DropdownMenuTrigger
              render={<Button variant="ghost" size="icon" aria-label="Ações da rodada" />}
            >
              <EllipsisIcon aria-hidden="true" className="text-muted-foreground size-5.5" />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-auto min-w-52">
              <DropdownMenuItem
                className="px-3"
                variant="destructive"
                onClick={() => {
                  setConfirming(true);
                }}
              >
                <Trash2Icon aria-hidden="true" />
                Excluir rodada
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        }
      />
      {!isDesktop && <p className="text-muted-foreground text-sm">{when}</p>}
      <Attempts
        roundId={roundId}
        terms={round.terms}
        attempts={round.attempts}
        roundDate={roundDate}
      />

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
