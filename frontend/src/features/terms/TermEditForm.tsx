import { Link } from "@tanstack/react-router";
import { useState, type SubmitEvent } from "react";
import { toast } from "sonner";

import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

import { extractApiError, GENERIC_ERROR_MESSAGE, messageFor } from "./error-messages";
import { FormField } from "./FormField";
import { useUpdateTerm } from "./useTermMutations";
import { preventImeEnter } from "@/lib/ime";

type TermDetail = components["schemas"]["TermDetailResponse"];

interface TermEditFormProps {
  term: TermDetail;
  onDone: () => void;
}

export function TermEditForm({ term, onDone }: TermEditFormProps) {
  const [text, setText] = useState(term.text);
  const [notes, setNotes] = useState(term.notes ?? "");
  const update = useUpdateTerm(term.id);

  const apiError = extractApiError(update.error);
  const errorFor = (field: "term" | "notes") =>
    apiError?.field === field ? messageFor(apiError) : undefined;
  const conflict = apiError?.code === "term_conflict" ? apiError.existing_term : undefined;
  const generalError =
    update.isError && !conflict && !errorFor("term") && !errorFor("notes")
      ? apiError
        ? messageFor(apiError)
        : GENERIC_ERROR_MESSAGE
      : undefined;

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    update.mutate(
      {
        params: { path: { term_id: term.id } },
        body: { term: text, notes: notes.trim() === "" ? null : notes },
      },
      {
        onSuccess: () => {
          toast.success("Termo atualizado.");
          onDone();
        },
      },
    );
  }

  return (
    <form className="space-y-4" onKeyDown={preventImeEnter} onSubmit={handleSubmit} noValidate>
      <FormField id="term" label="Termo" error={errorFor("term")}>
        {(props) => (
          <Input
            {...props}
            value={text}
            onChange={(event) => {
              setText(event.target.value);
            }}
            required
            maxLength={200}
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            autoComplete="off"
          />
        )}
      </FormField>
      <FormField id="notes" label="Notas" error={errorFor("notes")}>
        {(props) => (
          <Textarea
            {...props}
            value={notes}
            onChange={(event) => {
              setNotes(event.target.value);
            }}
            maxLength={2000}
            rows={4}
          />
        )}
      </FormField>
      {conflict && (
        <p role="alert" className="text-destructive text-sm">
          Já existe o termo{" "}
          <Link
            to="/terms/$termId"
            params={{ termId: conflict.id }}
            className="font-medium underline"
          >
            {conflict.text}
          </Link>
          .
        </p>
      )}
      {generalError && (
        <p role="alert" className="text-destructive text-sm">
          {generalError}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" disabled={update.isPending}>
          {update.isPending ? "Salvando…" : "Salvar"}
        </Button>
        <Button type="button" variant="outline" onClick={onDone} disabled={update.isPending}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}
