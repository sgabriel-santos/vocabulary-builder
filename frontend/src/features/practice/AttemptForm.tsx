import type { SubmitEvent } from "react";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

import { ATTEMPT_TEXT_MAX, isValidAttemptText } from "./attempt-text";
import { TEXT_LENGTH_MESSAGE } from "./useSubmitAttempt";
import { preventImeEnter, textLength } from "@/lib/ime";

interface AttemptFormProps {
  text: string;
  onTextChange: (text: string) => void;
  onSubmit: () => void;
  pending: boolean;
  /** Erro do último envio; o texto continua no campo (RF-010). */
  error: string | undefined;
  /** Falha da IA ou da rede: mostra "Tentar de novo", que reenvia o mesmo texto. */
  retryable?: boolean;
}

/** Campo da frase (RF-007), conferido antes do envio. */
export function AttemptForm({
  text,
  onTextChange,
  onSubmit,
  pending,
  error,
  retryable = false,
}: AttemptFormProps) {
  const valid = isValidAttemptText(text);
  // Campo ainda vazio não é erro: o botão só fica desativado.
  const lengthError = text !== "" && !valid ? TEXT_LENGTH_MESSAGE : undefined;
  const length = textLength(text.trim());

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (valid && !pending) onSubmit();
  }

  return (
    <form className="space-y-2" onKeyDown={preventImeEnter} onSubmit={handleSubmit}>
      <Label htmlFor="attempt-text">Sua frase</Label>
      <p id="attempt-text-hint" className="text-muted-foreground text-sm">
        Escreva até 2 frases em inglês usando os termos.
      </p>
      <Textarea
        id="attempt-text"
        lang="en"
        autoCapitalize="sentences"
        value={text}
        disabled={pending}
        aria-invalid={lengthError ? true : undefined}
        aria-describedby={
          lengthError ? "attempt-text-hint attempt-text-error" : "attempt-text-hint"
        }
        onChange={(event) => {
          onTextChange(event.target.value);
        }}
      />
      <div className="flex items-start justify-between gap-2">
        <p id="attempt-text-error" className="text-destructive text-sm">
          {lengthError}
        </p>
        <span className="text-muted-foreground shrink-0 text-xs tabular-nums">
          {length}/{ATTEMPT_TEXT_MAX}
        </span>
      </div>
      {error && (
        <div role="alert" className="flex flex-wrap items-center gap-2">
          <p className="text-destructive text-sm">{error}</p>
          {retryable && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={!valid || pending}
              onClick={onSubmit}
            >
              Tentar de novo
            </Button>
          )}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={!valid || pending}>
          Enviar
        </Button>
        {pending && (
          <p role="status" className="text-muted-foreground">
            Avaliando sua frase…
          </p>
        )}
      </div>
    </form>
  );
}
