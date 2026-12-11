import { useState, type SubmitEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { SENTENCE_LENGTH_MESSAGE } from "@/features/terms/error-messages";
import { FormField } from "@/features/terms/FormField";
import { preventImeEnter } from "@/lib/ime";

export interface SentenceValues {
  text: string;
  translation_pt: string | null;
}

interface SentenceFormProps {
  idPrefix: string;
  initial?: SentenceValues;
  pending: boolean;
  serverError?: string | undefined;
  onSubmit: (values: SentenceValues) => void;
  onCancel: () => void;
}

/** Frase própria (RF-008): texto obrigatório, tradução opcional. */
export function SentenceForm({
  idPrefix,
  initial,
  pending,
  serverError,
  onSubmit,
  onCancel,
}: SentenceFormProps) {
  const [text, setText] = useState(initial?.text ?? "");
  const [translation, setTranslation] = useState(initial?.translation_pt ?? "");
  const [clientError, setClientError] = useState<string>();

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (text.trim() === "") {
      setClientError(SENTENCE_LENGTH_MESSAGE);
      return;
    }
    setClientError(undefined);
    onSubmit({ text, translation_pt: translation.trim() === "" ? null : translation });
  }

  return (
    <form className="space-y-3" onKeyDown={preventImeEnter} onSubmit={handleSubmit} noValidate>
      <FormField id={`${idPrefix}-text`} label="Frase" error={clientError ?? serverError}>
        {(props) => (
          <Textarea
            {...props}
            value={text}
            onChange={(event) => {
              setText(event.target.value);
            }}
            maxLength={300}
            rows={2}
          />
        )}
      </FormField>
      <FormField id={`${idPrefix}-translation`} label="Tradução (opcional)">
        {(props) => (
          <Input
            {...props}
            value={translation}
            onChange={(event) => {
              setTranslation(event.target.value);
            }}
            maxLength={300}
          />
        )}
      </FormField>
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={pending}>
          {pending ? "Salvando…" : "Salvar"}
        </Button>
        <Button type="button" size="sm" variant="outline" onClick={onCancel} disabled={pending}>
          Cancelar
        </Button>
      </div>
    </form>
  );
}
