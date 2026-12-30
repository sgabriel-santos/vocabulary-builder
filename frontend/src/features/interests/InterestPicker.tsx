import { CheckIcon } from "lucide-react";

import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";

import { INTEREST_TOPICS, INTERESTS_TEXT_MAX, orderTopics } from "./topics";

interface InterestPickerProps {
  topics: string[];
  onTopicsChange: (topics: string[]) => void;
  text: string;
  onTextChange: (text: string) => void;
  error?: string | undefined;
  textClassName?: string;
}

/** Temas prontos e campo livre (RF-005). */
export function InterestPicker({
  topics,
  onTopicsChange,
  text,
  onTextChange,
  error,
  textClassName,
}: InterestPickerProps) {
  return (
    <div className="flex flex-col gap-3.5">
      <div role="group" aria-label="Temas" className="flex flex-wrap gap-2">
        {INTEREST_TOPICS.map(({ code, label }) => {
          const chosen = topics.includes(code);
          return (
            <button
              key={code}
              type="button"
              aria-pressed={chosen}
              className="bg-card border-border-strong aria-pressed:bg-primary aria-pressed:border-primary aria-pressed:text-primary-foreground focus-visible:ring-ring inline-flex h-11 items-center gap-1.5 rounded-full border px-3.5 text-[0.9375rem] font-semibold outline-none focus-visible:ring-3"
              onClick={() => {
                onTopicsChange(
                  orderTopics(
                    chosen ? topics.filter((topic) => topic !== code) : [...topics, code],
                  ),
                );
              }}
            >
              {chosen && <CheckIcon aria-hidden="true" strokeWidth={3} className="size-4" />}
              {label}
            </button>
          );
        })}
      </div>
      <div className="flex flex-col gap-1.5">
        <label htmlFor="interests" className="text-[0.9375rem] font-bold">
          Algo mais?
        </label>
        <Textarea
          id="interests"
          rows={2}
          aria-describedby={error ? "interests-error" : undefined}
          aria-invalid={error ? true : undefined}
          value={text}
          onChange={(event) => {
            onTextChange(event.target.value);
          }}
          maxLength={INTERESTS_TEXT_MAX}
          placeholder="Ex.: Fórmula 1, fotografia, k-dramas"
          className={cn("bg-card min-h-18.5 resize-none md:text-base", textClassName)}
        />
        <span className="text-muted-foreground self-end text-xs">
          {text.length}/{INTERESTS_TEXT_MAX}
        </span>
        {error && (
          <p id="interests-error" className="text-destructive text-sm">
            {error}
          </p>
        )}
      </div>
    </div>
  );
}
