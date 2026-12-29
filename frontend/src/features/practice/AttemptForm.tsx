import type { SubmitEvent } from "react";

import type { components } from "@/api/schema";
import { Notice } from "@/components/feedback/Notice";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { type AiBlock, LIMIT_DESCRIPTIONS, LIMIT_TITLES } from "@/features/ai-usage/limit-messages";
import { languageName } from "@/features/languages/languages";
import { preventImeEnter, textLength } from "@/lib/ime";

import { ATTEMPT_TEXT_MAX, isValidAttemptText } from "./attempt-text";
import { TEXT_LENGTH_MESSAGE } from "./useSubmitAttempt";

export const TEXT_KEPT_MESSAGE = "Sua frase continua aqui. Tente de novo em instantes.";

interface AttemptFormProps {
  text: string;
  onTextChange: (text: string) => void;
  onSubmit: () => void;
  pending: boolean;
  /** Erro do último envio; o texto continua no campo (RF-010). */
  error: string | undefined;
  /** Falha da IA ou da rede: o botão vira "Tentar de novo" e reenvia o que está no campo. */
  retryable?: boolean;
  /** Envio recusado por limite de IA (RN-011). */
  limit?: AiBlock | undefined;
  language?: components["schemas"]["Language"];
}

/** Campo da frase (RF-007), conferido antes do envio. */
export function AttemptForm({
  text,
  onTextChange,
  onSubmit,
  pending,
  error,
  retryable = false,
  limit,
  language = "en",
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
    <form className="flex flex-col gap-3" onKeyDown={preventImeEnter} onSubmit={handleSubmit}>
      <div className="flex flex-col gap-1.5 lg:gap-4">
        <Label htmlFor="attempt-text" className="text-sm font-bold lg:min-h-11 lg:text-[0.9375rem]">
          Sua frase
        </Label>
        <Textarea
          id="attempt-text"
          lang={language}
          autoCapitalize="sentences"
          placeholder={`Escreva em ${languageName(language, undefined).toLowerCase()} usando os termos…`}
          className="min-h-30 rounded-[0.875rem] leading-normal md:text-base lg:min-h-56 lg:px-4.5 lg:py-4 lg:text-lg"
          value={text}
          disabled={pending}
          aria-invalid={lengthError ? true : undefined}
          aria-describedby={lengthError ? "attempt-text-error" : undefined}
          onChange={(event) => {
            onTextChange(event.target.value);
          }}
        />
        <div className="flex items-start justify-between gap-2 lg:-mt-2">
          <p id="attempt-text-error" className="text-danger-text text-sm">
            {lengthError}
          </p>
          <span className="text-muted-foreground shrink-0 text-xs tabular-nums lg:text-[0.8125rem]">
            {length}/{ATTEMPT_TEXT_MAX}
          </span>
        </div>
      </div>
      {limit && (
        <Notice
          tone="warning"
          title={LIMIT_TITLES[limit]}
          description={LIMIT_DESCRIPTIONS.practice[limit]}
        />
      )}
      {error && (
        <Notice
          tone="danger"
          title={error}
          description={retryable ? TEXT_KEPT_MESSAGE : undefined}
        />
      )}
      <Button type="submit" size="lg" className="w-full" disabled={!valid || pending}>
        {error && retryable ? "Tentar de novo" : "Enviar"}
      </Button>
      {pending && (
        <p role="status" className="text-muted-foreground text-center">
          Avaliando sua frase…
        </p>
      )}
    </form>
  );
}
