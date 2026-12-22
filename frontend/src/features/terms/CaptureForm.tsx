import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useRef, useState, type ReactNode, type SubmitEvent } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { savedInNotice } from "@/features/languages/languages";
import { languagesQueryOptions } from "@/features/languages/useLanguages";

import { extractApiError, GENERIC_ERROR_MESSAGE, messageFor } from "./error-messages";
import { useCaptureTerm } from "./useCaptureTerm";
import { preventImeEnter } from "@/lib/ime";

const EMPTY = { term: "", context_sentence: "", source_url: "", source_timestamp: "", notes: "" };
type Fields = typeof EMPTY;
type FieldName = keyof Fields;

function isFieldName(field: string | null | undefined): field is FieldName {
  return field != null && field in EMPTY;
}

const orNull = (value: string) => (value.trim() === "" ? null : value);

export function CaptureForm({ initialTerm = "" }: { initialTerm?: string }) {
  const [fields, setFields] = useState<Fields>({ ...EMPTY, term: initialTerm });
  const termRef = useRef<HTMLInputElement>(null);
  const capture = useCaptureTerm();
  const navigate = useNavigate();
  const languages = useQuery(languagesQueryOptions()).data;

  const apiError = extractApiError(capture.error);
  const fieldError = apiError && isFieldName(apiError.field) ? apiError.field : undefined;
  const generalError =
    capture.isError && !fieldError
      ? apiError
        ? messageFor(apiError)
        : GENERIC_ERROR_MESSAGE
      : undefined;

  function update(name: FieldName) {
    return (event: { target: { value: string } }) => {
      setFields((current) => ({ ...current, [name]: event.target.value }));
    };
  }

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    capture.mutate(
      {
        body: {
          term: fields.term,
          context_sentence: orNull(fields.context_sentence),
          source_url: orNull(fields.source_url),
          source_timestamp: orNull(fields.source_timestamp),
          notes: orNull(fields.notes),
        },
      },
      {
        onSuccess: (data) => {
          setFields(EMPTY);
          termRef.current?.focus();
          const notice = savedInNotice(data.language, languages);
          if (notice) toast.info(notice);
          if (data.created) {
            toast.success("Termo salvo.");
          } else {
            toast.info("Termo já existia; nova ocorrência adicionada.", {
              action: {
                label: "Ver termo",
                onClick: () => {
                  void navigate({ to: "/terms/$termId", params: { termId: data.term.id } });
                },
              },
            });
          }
        },
      },
    );
  }

  function field(name: FieldName, label: string, control: (props: FieldProps) => ReactNode) {
    const error = fieldError === name && apiError ? messageFor(apiError) : undefined;
    const errorId = `${name}-error`;
    return (
      <div className="space-y-2">
        <Label htmlFor={name}>{label}</Label>
        {control({
          id: name,
          name,
          value: fields[name],
          onChange: update(name),
          "aria-invalid": error ? true : undefined,
          "aria-describedby": error ? errorId : undefined,
        })}
        {error && (
          <p id={errorId} className="text-destructive text-sm">
            {error}
          </p>
        )}
      </div>
    );
  }

  return (
    <form className="space-y-4" onKeyDown={preventImeEnter} onSubmit={handleSubmit} noValidate>
      {field("term", "Termo", (props) => (
        <Input
          {...props}
          ref={termRef}
          autoFocus
          required
          maxLength={200}
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          autoComplete="off"
        />
      ))}
      {field("context_sentence", "Frase de contexto", (props) => (
        <Textarea {...props} maxLength={1000} rows={3} />
      ))}
      {field("source_url", "URL da fonte", (props) => (
        <Input {...props} type="url" inputMode="url" maxLength={2048} autoComplete="off" />
      ))}
      {field("source_timestamp", "Timestamp", (props) => (
        <Input {...props} placeholder="mm:ss" inputMode="text" autoComplete="off" />
      ))}
      {field("notes", "Notas", (props) => (
        <Textarea {...props} maxLength={2000} rows={3} />
      ))}
      {generalError && (
        <p role="alert" className="text-destructive text-sm">
          {generalError}
        </p>
      )}
      <Button type="submit" className="w-full" disabled={capture.isPending}>
        {capture.isPending ? "Salvando…" : "Salvar"}
      </Button>
    </form>
  );
}

interface FieldProps {
  id: string;
  name: string;
  value: string;
  onChange: (event: { target: { value: string } }) => void;
  "aria-invalid": true | undefined;
  "aria-describedby": string | undefined;
}
