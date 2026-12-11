import { Link } from "@tanstack/react-router";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { $api, ApiError } from "@/api/client";
import type { components } from "@/api/schema";
import { Button, buttonVariants } from "@/components/ui/button";
import { AudioButton } from "@/features/audio/AudioButton";
import { RetryAudioButton } from "@/features/audio/RetryAudioButton";
import { EnrichmentEditForm } from "@/features/enrichment/EnrichmentEditForm";
import { EnrichmentNotices } from "@/features/enrichment/EnrichmentNotices";
import { EnrichmentView } from "@/features/enrichment/EnrichmentView";
import { MergeBanner } from "@/features/enrichment/MergeBanner";
import { AUDIO_POLL_MAX_MS, isProcessing, POLL_INTERVAL_MS } from "@/features/enrichment/polling";
import { ProcessingNotice } from "@/features/enrichment/ProcessingNotice";
import { ReprocessButton } from "@/features/enrichment/ReprocessButton";
import { SentenceList } from "@/features/enrichment/SentenceList";
import { StatusBadges } from "@/features/enrichment/StatusBadge";
import { ReviewBlock } from "@/features/review/ReviewBlock";

import { ConfirmDialog } from "./ConfirmDialog";
import { extractApiError, GENERIC_ERROR_MESSAGE, messageFor } from "./error-messages";
import { OccurrenceItem } from "./OccurrenceItem";
import { TermPracticeSection } from "./TermPracticeSection";
import { TermEditForm } from "./TermEditForm";
import { useDeleteTerm, useRefreshTerm } from "./useTermMutations";

type Detail = components["schemas"]["TermDetailResponse"];

/** Identifica os áudios "gerando"; `null` sem nenhum. */
function generatingSignature(term: Detail): string | null {
  const generating = [
    term.audio,
    ...term.sentences.map((sentence) => sentence.audio),
    ...term.occurrences.map((occurrence) => occurrence.context_audio),
  ].filter((audio) => audio?.status === "generating");
  if (generating.length === 0) return null;
  return generating.map((audio) => audio?.clip_id ?? "new").join(",");
}

function deleteTitle(text: string, count: number): string {
  return count === 1
    ? `Excluir ${text} e sua 1 ocorrência?`
    : `Excluir ${text} e suas ${String(count)} ocorrências?`;
}

export function TermDetail({ termId }: { termId: string }) {
  const audioPoll = useRef<{ signature: string; since: number } | null>(null);
  const query = $api.useQuery(
    "get",
    "/api/v1/terms/{term_id}",
    { params: { path: { term_id: termId } } },
    {
      // Enquanto o termo está na fila, sempre; áudio "gerando", até AUDIO_POLL_MAX_MS sem mudança.
      refetchInterval: (current) => {
        const data = current.state.data;
        if (!data) return false;
        if (isProcessing(data.status)) return POLL_INTERVAL_MS;
        const signature = generatingSignature(data);
        if (signature === null) {
          audioPoll.current = null;
          return false;
        }
        const now = Date.now();
        if (audioPoll.current?.signature !== signature) {
          audioPoll.current = { signature, since: now };
        }
        return now - audioPoll.current.since < AUDIO_POLL_MAX_MS ? POLL_INTERVAL_MS : false;
      },
    },
  );
  const [editing, setEditing] = useState(false);
  const [editingEnrichment, setEditingEnrichment] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const remove = useDeleteTerm(termId);
  const refresh = useRefreshTerm(termId);

  if (query.isPending) {
    return <p className="text-muted-foreground">Carregando…</p>;
  }
  if (query.isError) {
    if (query.error instanceof ApiError && query.error.status === 404) {
      return (
        <div className="space-y-3">
          <p>Termo não encontrado.</p>
          <Link to="/terms" className={buttonVariants({ variant: "outline" })}>
            Voltar para a lista
          </Link>
        </div>
      );
    }
    return (
      <div role="alert" className="space-y-2">
        <p className="text-destructive">Não foi possível carregar o termo.</p>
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

  const term = query.data;
  const senses = term.enrichment?.payload.senses ?? [];

  function handleDelete() {
    remove.mutate(
      { params: { path: { term_id: termId } } },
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
      {editing ? (
        <TermEditForm
          term={term}
          onDone={() => {
            setEditing(false);
          }}
        />
      ) : (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-semibold break-words">{term.text}</h1>
            <AudioButton audio={term.audio} label={term.text} variant="term" />
            <RetryAudioButton audio={term.audio} onRefresh={refresh} />
            <StatusBadges status={term.status} mergePending={term.merge_proposal !== null} />
          </div>
          {term.notes && <p className="break-words whitespace-pre-wrap">{term.notes}</p>}
          <div className="flex flex-wrap gap-2">
            <Button
              variant="outline"
              aria-label="Editar termo"
              onClick={() => {
                setEditing(true);
              }}
            >
              Editar
            </Button>
            <ReprocessButton term={term} />
            <Button
              variant="destructive"
              aria-label="Excluir termo"
              onClick={() => {
                setConfirming(true);
              }}
            >
              Excluir
            </Button>
          </div>
        </div>
      )}

      {term.review && <ReviewBlock termId={termId} review={term.review} />}

      <section className="space-y-4">
        <h2 className="sr-only">Enriquecimento</h2>
        {term.merge_proposal && <MergeBanner term={term} proposal={term.merge_proposal} />}
        <EnrichmentNotices term={term} />
        {isProcessing(term.status) && <ProcessingNotice hasPrevious={term.enrichment !== null} />}
        {term.enrichment &&
          (editingEnrichment ? (
            <EnrichmentEditForm
              termId={termId}
              payload={term.enrichment.payload}
              language={term.language}
              onDone={() => {
                setEditingEnrichment(false);
              }}
            />
          ) : (
            <>
              <EnrichmentView payload={term.enrichment.payload} language={term.language} />
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setEditingEnrichment(true);
                }}
              >
                Editar enriquecimento
              </Button>
            </>
          ))}
      </section>

      {term.enrichment && (
        <SentenceList termId={termId} sentences={term.sentences} occurrences={term.occurrences} />
      )}

      <TermPracticeSection rounds={term.practice_rounds} />

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Ocorrências</h2>
        {term.occurrences.length === 0 ? (
          <p className="text-muted-foreground">Nenhuma ocorrência.</p>
        ) : (
          <ul className="divide-y">
            {term.occurrences.map((occurrence) => (
              <li key={occurrence.id} className="py-3">
                <OccurrenceItem
                  termId={termId}
                  occurrence={occurrence}
                  sense={
                    occurrence.sense_index == null ? undefined : senses[occurrence.sense_index]
                  }
                />
              </li>
            ))}
          </ul>
        )}
      </section>

      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title={deleteTitle(term.text, term.occurrences.length)}
        pending={remove.isPending}
        onConfirm={handleDelete}
      />
    </div>
  );
}
