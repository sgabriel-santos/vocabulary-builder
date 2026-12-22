import { useState, type SubmitEvent } from "react";
import { toast } from "sonner";

import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

import { extractApiError, GENERIC_ERROR_MESSAGE, messageFor } from "./error-messages";
import { formatTimestamp } from "./format";
import { FormField } from "./FormField";
import { useRefreshTerm, useUpdateOccurrence } from "./useTermMutations";
import { preventImeEnter } from "@/lib/ime";

type Occurrence = components["schemas"]["OccurrenceResponse"];
type FieldName = "context_sentence" | "source_url" | "source_timestamp";

const FIELDS: readonly FieldName[] = ["context_sentence", "source_url", "source_timestamp"];
const orNull = (value: string) => (value.trim() === "" ? null : value);

interface OccurrenceEditFormProps {
  termId: string;
  occurrence: Occurrence;
  onDone: () => void;
}

export function OccurrenceEditForm({ termId, occurrence, onDone }: OccurrenceEditFormProps) {
  const [fields, setFields] = useState<Record<FieldName, string>>({
    context_sentence: occurrence.context_sentence ?? "",
    source_url: occurrence.source_url ?? "",
    source_timestamp:
      occurrence.source_timestamp_seconds == null
        ? ""
        : formatTimestamp(occurrence.source_timestamp_seconds),
  });
  const update = useUpdateOccurrence(termId);
  const refresh = useRefreshTerm(termId);

  const apiError = extractApiError(update.error);
  const fieldError = FIELDS.find((name) => name === apiError?.field);
  const generalError =
    update.isError && !fieldError
      ? apiError
        ? messageFor(apiError)
        : GENERIC_ERROR_MESSAGE
      : undefined;
  const id = (name: FieldName) => `${name}-${occurrence.id}`;
  const errorFor = (name: FieldName) =>
    fieldError === name && apiError ? messageFor(apiError) : undefined;
  const change = (name: FieldName) => (event: { target: { value: string } }) => {
    setFields((current) => ({ ...current, [name]: event.target.value }));
  };

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    update.mutate(
      {
        params: { path: { term_id: termId, occurrence_id: occurrence.id } },
        body: {
          context_sentence: orNull(fields.context_sentence),
          source_url: orNull(fields.source_url),
          source_timestamp: orNull(fields.source_timestamp),
        },
      },
      {
        onSuccess: () => {
          toast.success("Ocorrência atualizada.");
          onDone();
        },
        onError: (error) => {
          if (extractApiError(error)?.code === "occurrence_not_found") {
            toast.error("Ocorrência não encontrada.");
            void refresh();
          }
        },
      },
    );
  }

  return (
    <form className="space-y-3" onKeyDown={preventImeEnter} onSubmit={handleSubmit} noValidate>
      <FormField
        id={id("context_sentence")}
        label="Frase em que apareceu"
        error={errorFor("context_sentence")}
      >
        {(props) => (
          <Textarea
            {...props}
            value={fields.context_sentence}
            onChange={change("context_sentence")}
            maxLength={1000}
            rows={3}
          />
        )}
      </FormField>
      <FormField id={id("source_url")} label="Link da fonte" error={errorFor("source_url")}>
        {(props) => (
          <Input
            {...props}
            value={fields.source_url}
            onChange={change("source_url")}
            type="url"
            inputMode="url"
            maxLength={2048}
            autoComplete="off"
          />
        )}
      </FormField>
      <FormField id={id("source_timestamp")} label="Minuto" error={errorFor("source_timestamp")}>
        {(props) => (
          <Input
            {...props}
            value={fields.source_timestamp}
            onChange={change("source_timestamp")}
            placeholder="mm:ss"
            autoComplete="off"
          />
        )}
      </FormField>
      {generalError && (
        <p role="alert" className="text-destructive text-sm">
          {generalError}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={update.isPending}>
          {update.isPending ? "Salvando…" : "Salvar"}
        </Button>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={onDone}
          disabled={update.isPending}
        >
          Cancelar
        </Button>
      </div>
    </form>
  );
}
