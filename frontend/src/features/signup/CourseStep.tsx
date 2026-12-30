import { Check } from "lucide-react";
import type { SubmitEvent } from "react";

import { Notice } from "@/components/feedback/Notice";
import { Button } from "@/components/ui/button";
import { AuthTitle } from "@/features/auth/AuthTitle";
import { Flag } from "@/features/languages/Flag";
import {
  CEFR_LEVELS,
  languageName,
  type CefrLevel,
  type Language,
} from "@/features/languages/languages";
import { cn } from "@/lib/utils";

import { LearnMore } from "./LearnMore";
import { useStartAtTop } from "./step-transition";

const LANGUAGES: readonly Language[] = ["en", "ko"];

const LEVELS: Record<CefrLevel, { name: string; explanation: string }> = {
  A1: { name: "Iniciante", explanation: "Estou começando agora." },
  A2: { name: "Básico", explanation: "Entendo frases simples." },
  B1: { name: "Intermediário", explanation: "Converso sobre assuntos conhecidos." },
  B2: { name: "Intermediário avançado", explanation: "Acompanho séries e notícias." },
  C1: { name: "Avançado", explanation: "Falo com facilidade sobre quase tudo." },
  C2: { name: "Proficiente", explanation: "Entendo praticamente tudo." },
};

// O rádio continua ali para o teclado e o leitor de tela; quem aparece é o rótulo.
const OPTION_CLASS =
  "has-checked:bg-secondary has-focus-visible:ring-ring relative flex cursor-pointer items-center has-focus-visible:ring-3";

interface CourseStepProps {
  language: Language;
  onLanguageChange: (language: Language) => void;
  level: CefrLevel;
  onLevelChange: (level: CefrLevel) => void;
  notice: { title: string; description?: string } | undefined;
  creating: boolean;
  onSubmit: () => void;
}

/** Passo 2: "O que você vai estudar?". */
export function CourseStep(props: CourseStepProps) {
  useStartAtTop();

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    props.onSubmit();
  }

  return (
    <form className="flex flex-col gap-4.5" onSubmit={handleSubmit}>
      <AuthTitle step={2}>O que você vai estudar?</AuthTitle>

      <div className="flex flex-col gap-1.5">
        <p id="language-label" className="text-sm font-bold">
          Idioma
        </p>
        <div
          role="radiogroup"
          aria-labelledby="language-label"
          className="grid grid-cols-2 gap-2.5"
        >
          {LANGUAGES.map((language) => (
            <label
              key={language}
              className={cn(
                OPTION_CLASS,
                "has-checked:border-primary border-border h-14 gap-2.5 rounded-lg border px-3 has-checked:inset-shadow-[0_0_0_1px_var(--primary)]",
              )}
            >
              <input
                type="radio"
                name="language"
                className="peer sr-only"
                checked={props.language === language}
                onChange={() => {
                  props.onLanguageChange(language);
                }}
              />
              <Flag language={language} />
              <span className="text-base font-bold">{languageName(language, undefined)}</span>
              <Check
                aria-hidden="true"
                strokeWidth={2.5}
                className="text-primary invisible ml-auto size-5 shrink-0 peer-checked:visible"
              />
            </label>
          ))}
        </div>
        <p className="text-muted-foreground text-sm">Você pode adicionar outros idiomas depois.</p>
      </div>

      <div className="flex flex-col gap-1.5">
        <p id="level-label" className="text-sm font-bold">
          Seu nível
        </p>
        <div className="text-muted-foreground text-sm">
          Ajusta as explicações e as frases dos seus termos.{" "}
          <LearnMore topic="level" language={props.language} />
        </div>
        <div
          role="radiogroup"
          aria-labelledby="level-label"
          className="border-border divide-border mt-1.5 divide-y overflow-hidden rounded-lg border"
        >
          {CEFR_LEVELS.map((level) => (
            <label
              key={level}
              className={cn(
                OPTION_CLASS,
                "min-h-14.5 gap-3 px-3.5 py-2 has-focus-visible:ring-inset",
              )}
            >
              <input
                type="radio"
                name="level"
                className="peer sr-only"
                checked={props.level === level}
                onChange={() => {
                  props.onLevelChange(level);
                }}
              />
              <span className="font-heading text-primary w-6.5 shrink-0 text-base font-bold">
                {level}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-[0.9375rem] leading-[1.3] font-bold">
                  {LEVELS[level].name}
                </span>
                <span className="text-muted-foreground block text-sm leading-[1.35]">
                  {LEVELS[level].explanation}
                </span>
              </span>
              <Check
                aria-hidden="true"
                strokeWidth={2.5}
                className="text-primary hidden size-5 shrink-0 peer-checked:block"
              />
            </label>
          ))}
        </div>
        <p className="text-muted-foreground text-sm">Dá para mudar o nível depois.</p>
      </div>

      {props.notice && <Notice tone="danger" {...props.notice} />}
      <Button type="submit" size="lg" className="mt-1.5 w-full" disabled={props.creating}>
        {props.creating ? "Criando…" : "Criar conta"}
      </Button>
    </form>
  );
}
