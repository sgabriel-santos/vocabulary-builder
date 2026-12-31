import { CheckIcon } from "lucide-react";

import type { components } from "@/api/schema";
import { Badge } from "@/components/ui/badge";
import { type Language, SPEECH_LEVEL_LABELS } from "@/features/languages/languages";
import { cn } from "@/lib/utils";

export type Suggestion = components["schemas"]["SuggestionResponse"];

function ExistingTerm() {
  return (
    <span className="mt-1.5 flex items-center gap-2 border-t pt-3 text-[0.9375rem] font-semibold lg:text-[1.0625rem]">
      <CheckIcon aria-hidden="true" className="text-success-text size-5 shrink-0" />
      Você já tem este termo
    </span>
  );
}

export function SingleSuggestion({
  suggestion,
  language,
  languageLabel,
}: {
  suggestion: Suggestion;
  language: Language;
  languageLabel: string;
}) {
  return (
    <div className="flex flex-col gap-2">
      <h2 className="text-muted-foreground text-sm font-bold lg:text-[0.9375rem]">
        Em {languageLabel}
      </h2>
      <div className="bg-card flex flex-col gap-2 rounded-xl border p-4.5 lg:p-6">
        <p className="flex flex-wrap items-baseline gap-x-2.5">
          <span lang={language} className="text-[1.75rem] leading-tight font-bold lg:text-3xl">
            {suggestion.expression}
          </span>
          {suggestion.romanization && (
            <span className="text-muted-foreground text-[0.9375rem] lg:text-[1.0625rem]">
              {suggestion.romanization}
            </span>
          )}
        </p>
        {suggestion.explanation_pt && (
          <p className="text-[0.9375rem] lg:text-[1.0625rem]">{suggestion.explanation_pt}</p>
        )}
        {suggestion.speech_level && (
          <Badge variant="secondary">{SPEECH_LEVEL_LABELS[suggestion.speech_level]}</Badge>
        )}
        {suggestion.existing_term && <ExistingTerm />}
      </div>
    </div>
  );
}

export function SuggestionOptions({
  suggestions,
  language,
  selected,
  onSelect,
  disabled,
}: {
  suggestions: Suggestion[];
  language: Language;
  selected: number;
  onSelect: (index: number) => void;
  disabled: boolean;
}) {
  return (
    <div className="flex flex-col gap-2.5">
      <h2
        id="suggestion-question"
        className="text-muted-foreground text-sm font-bold lg:text-[0.9375rem]"
      >
        Qual você quer dizer?
      </h2>
      <div
        role="radiogroup"
        aria-labelledby="suggestion-question"
        className="flex flex-col gap-2.5 lg:grid lg:grid-cols-2 lg:gap-4"
      >
        {suggestions.map((suggestion, index) => (
          <label
            key={suggestion.expression}
            className={cn(
              "flex cursor-pointer items-start gap-3 rounded-xl border-2 p-3.5 lg:p-5",
              index === selected ? "border-primary bg-secondary" : "bg-card border-border",
            )}
          >
            <input
              type="radio"
              name="suggestion"
              className="accent-primary mt-0.5 size-5.5 shrink-0"
              checked={index === selected}
              disabled={disabled}
              onChange={() => {
                onSelect(index);
              }}
            />
            <span className="flex min-w-0 flex-1 flex-col gap-1">
              <span className="text-[0.90625rem] font-bold lg:text-base">
                {suggestion.distinction_pt}
              </span>
              <span className="flex flex-wrap items-baseline gap-x-2">
                <span
                  lang={language}
                  className="text-[1.375rem] leading-tight font-bold lg:text-[1.625rem]"
                >
                  {suggestion.expression}
                </span>
                {suggestion.romanization && (
                  <span className="text-muted-foreground text-[0.9375rem] lg:text-base">
                    {suggestion.romanization}
                  </span>
                )}
              </span>
              {suggestion.explanation_pt && (
                <span className="text-muted-foreground text-[0.90625rem] lg:text-base">
                  {suggestion.explanation_pt}
                </span>
              )}
              {suggestion.existing_term && <ExistingTerm />}
            </span>
          </label>
        ))}
      </div>
    </div>
  );
}
