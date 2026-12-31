import { useState } from "react";
import { toast } from "sonner";

import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { RetryAudioButton } from "@/features/audio/RetryAudioButton";
import { SentenceAudio } from "@/features/audio/SentenceAudio";

import { ConfirmDialog } from "./ConfirmDialog";
import { extractApiError, GENERIC_ERROR_MESSAGE, messageFor } from "./error-messages";
import { formatDate, formatTimestamp } from "./format";
import { OccurrenceEditForm } from "./OccurrenceEditForm";
import { useDeleteOccurrence, useRefreshTerm } from "./useTermMutations";

type Occurrence = components["schemas"]["OccurrenceResponse"];
type Sense = components["schemas"]["SenseResponse"];

interface OccurrenceItemProps {
  termId: string;
  occurrence: Occurrence;
  /** Sentido em que a frase de contexto usa o termo (RN-003). */
  sense?: Sense | undefined;
}

export function OccurrenceItem({ termId, occurrence, sense }: OccurrenceItemProps) {
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const remove = useDeleteOccurrence(termId);
  const refresh = useRefreshTerm(termId);

  function handleDelete() {
    remove.mutate(
      { params: { path: { term_id: termId, occurrence_id: occurrence.id } } },
      {
        onSuccess: () => {
          setConfirming(false);
          toast.success("Ocorrência excluída.");
        },
        onError: (error) => {
          setConfirming(false);
          const apiError = extractApiError(error);
          toast.error(apiError ? messageFor(apiError) : GENERIC_ERROR_MESSAGE);
          if (apiError?.code === "occurrence_not_found") void refresh();
        },
      },
    );
  }

  if (editing) {
    return (
      <OccurrenceEditForm
        termId={termId}
        occurrence={occurrence}
        onDone={() => {
          setEditing(false);
        }}
      />
    );
  }

  const timestamp =
    occurrence.source_timestamp_seconds == null
      ? undefined
      : formatTimestamp(occurrence.source_timestamp_seconds);

  const distinction = occurrence.source_distinction_pt;

  return (
    <div className="space-y-2">
      <p className="font-medium break-words">{occurrence.original_text}</p>
      {occurrence.source_text_pt && (
        <p className="text-muted-foreground text-sm break-words">
          Você escreveu: "{occurrence.source_text_pt}"
          {distinction &&
            ` (${distinction.charAt(0).toLocaleLowerCase("pt-BR")}${distinction.slice(1)})`}
        </p>
      )}
      {occurrence.context_sentence && (
        <div className="space-y-1">
          <p className="break-words whitespace-pre-wrap">{occurrence.context_sentence}</p>
          {occurrence.context_translation && (
            <p className="text-muted-foreground text-sm leading-normal break-words whitespace-pre-wrap">
              {occurrence.context_translation}
            </p>
          )}
          {occurrence.context_audio && (
            <div className="-ml-1 flex flex-wrap items-center gap-1 pt-1.5">
              <SentenceAudio audio={occurrence.context_audio} label={occurrence.context_sentence} />
              <RetryAudioButton audio={occurrence.context_audio} onRefresh={refresh} />
            </div>
          )}
        </div>
      )}
      {sense && occurrence.sense_index != null && (
        <p className="text-muted-foreground text-sm break-words">
          Sentido {occurrence.sense_index + 1}: {sense.display_definition}
        </p>
      )}
      <p className="text-muted-foreground flex flex-wrap gap-x-2 text-sm">
        {occurrence.source_url && (
          <a
            href={occurrence.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-primary break-all hover:underline"
          >
            {occurrence.source_url}
          </a>
        )}
        {timestamp && <span>em {timestamp}</span>}
        <span>Capturado em {formatDate(occurrence.captured_at, { withTime: true })}</span>
      </p>
      <div className="flex gap-2">
        <Button
          size="sm"
          variant="outline"
          aria-label="Editar ocorrência"
          onClick={() => {
            setEditing(true);
          }}
        >
          Editar
        </Button>
        <Button
          size="sm"
          variant="destructive"
          aria-label="Excluir ocorrência"
          onClick={() => {
            setConfirming(true);
          }}
        >
          Excluir
        </Button>
      </div>
      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title="Excluir esta ocorrência?"
        pending={remove.isPending}
        onConfirm={handleDelete}
      />
    </div>
  );
}
