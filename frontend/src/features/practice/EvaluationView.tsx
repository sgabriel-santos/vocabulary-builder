import { CheckIcon } from "lucide-react";
import { useId, type ReactNode } from "react";

import type { components } from "@/api/schema";
import { AudioButton } from "@/features/audio/AudioButton";
import { RetryAudioButton } from "@/features/audio/RetryAudioButton";
import { useIsDesktop } from "@/lib/useIsDesktop";
import { cn } from "@/lib/utils";

import { NATURALNESS_LABELS } from "./labels";
import { VerdictPill } from "./pills";

type Evaluation = components["schemas"]["EvaluationOut"];
type AudioRef = components["schemas"]["AudioRefOut"];

interface EvaluationViewProps {
  evaluation: Evaluation;
  suggestedAudio: AudioRef;
  onAudioRefresh: () => Promise<unknown>;
  /** Cartão com a frase avaliada, sempre no topo. */
  sentence?: ReactNode;
  /** Gravação da tentativa: o usuário lendo a versão sugerida. */
  recordingSlot?: ReactNode;
  /** No desktop, frase e correções ao lado do resultado por termo. */
  columns?: boolean;
  /** Tela "Rodada": "Por termo" em cartão também no celular. */
  termsCard?: boolean;
}

function Block({
  title,
  className,
  children,
}: {
  title: string;
  className?: string;
  children: ReactNode;
}) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className={cn("flex flex-col gap-2", className)}>
      <h2 id={headingId} className="text-[0.9375rem] font-bold">
        {title}
      </h2>
      {children}
    </section>
  );
}

function Summary({ evaluation }: { evaluation: Evaluation }) {
  const good = evaluation.terms.filter((assessment) => assessment.verdict === "good").length;
  const mostlyGood = good * 2 >= evaluation.terms.length;
  return (
    <section
      aria-label="Resumo"
      className={cn(
        "flex items-center gap-3 rounded-[1rem] px-4 py-3.5",
        mostlyGood ? "bg-success-soft" : "bg-warning-soft",
      )}
    >
      <p
        className={cn(
          "font-heading text-[1.75rem] font-bold",
          mostlyGood ? "text-success-text" : "text-warning-text",
        )}
      >
        {good}/{evaluation.terms.length}
      </p>
      <div className="min-w-0 text-sm leading-[1.45]">
        <p className="font-bold">termos bem usados</p>
        <p className="text-muted-foreground break-words">
          Naturalidade: {NATURALNESS_LABELS[evaluation.naturalness].toLowerCase()}
          {evaluation.comment_pt && `. ${evaluation.comment_pt}`}
        </p>
      </div>
    </section>
  );
}

function TermVerdicts({ evaluation, card }: { evaluation: Evaluation; card: boolean }) {
  return (
    <Block
      title="Por termo"
      className={cn("gap-0.5", card && "bg-card rounded-xl border px-4.5 pt-4 pb-1.5")}
    >
      <ul>
        {evaluation.terms.map((assessment) => (
          <li
            key={assessment.term}
            className={cn("flex flex-col gap-1 border-b py-3", card && "last:border-b-0")}
          >
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-base font-bold break-words">{assessment.term_text}</span>
              {assessment.sense_used && (
                <span className="text-muted-foreground text-sm">{assessment.sense_used}</span>
              )}
              <span className="ml-auto">
                <VerdictPill verdict={assessment.verdict} />
              </span>
            </div>
            {assessment.explanation_pt && (
              <p className="text-muted-foreground text-sm leading-normal break-words">
                {assessment.explanation_pt}
              </p>
            )}
          </li>
        ))}
      </ul>
    </Block>
  );
}

function Corrections({ evaluation }: { evaluation: Evaluation }) {
  return (
    <Block title="Correções">
      {evaluation.corrections.length === 0 ? (
        <div className="bg-card flex items-center gap-2 rounded-[0.875rem] border px-3.5 py-3 text-[0.9375rem]">
          <CheckIcon aria-hidden="true" className="text-success-text size-4.5 shrink-0 stroke-3" />
          <p>Nenhuma correção: o texto está correto.</p>
        </div>
      ) : (
        <ul className="flex flex-col gap-2">
          {evaluation.corrections.map((correction, index) => (
            <li
              key={index}
              className="bg-card flex flex-col gap-1 rounded-[0.875rem] border px-3.5 py-3"
            >
              <p className="text-[0.9375rem] break-words">
                <del className="text-danger-text">{correction.original}</del>
                {" → "}
                <ins className="text-success-text font-bold no-underline">
                  {correction.corrected}
                </ins>
              </p>
              <p className="text-muted-foreground text-sm leading-normal break-words">
                {correction.explanation_pt}
              </p>
            </li>
          ))}
        </ul>
      )}
    </Block>
  );
}

/** RF-020: frase, resumo, por termo, correções e versão sugerida. */
export function EvaluationView({
  evaluation,
  suggestedAudio,
  onAudioRefresh,
  sentence,
  recordingSlot,
  columns = false,
  termsCard = false,
}: EvaluationViewProps) {
  const sideBySide = useIsDesktop() && columns;
  const summary = <Summary evaluation={evaluation} />;
  const terms = <TermVerdicts evaluation={evaluation} card={termsCard || sideBySide} />;
  const corrections = <Corrections evaluation={evaluation} />;
  const buttonClass = termsCard ? "bg-card size-11 lg:size-11" : "size-10";
  const suggested = (
    <Block title="Versão sugerida">
      <div className="bg-secondary flex flex-col gap-2.5 rounded-[1rem] px-4 py-3.5">
        <p className="text-base leading-[1.55] break-words">{evaluation.suggested_text}</p>
        <div className="flex flex-wrap items-center gap-2">
          <AudioButton
            audio={suggestedAudio}
            label={evaluation.suggested_text}
            variant="sentence"
            className={buttonClass}
          />
          <AudioButton
            audio={suggestedAudio}
            label={evaluation.suggested_text}
            variant="sentence"
            slow
            className={termsCard ? "bg-card h-11 lg:h-11" : "h-10"}
          />
          <RetryAudioButton audio={suggestedAudio} onRefresh={onAudioRefresh} />
          {recordingSlot}
        </div>
      </div>
    </Block>
  );

  if (sideBySide) {
    return (
      <div className="flex flex-wrap items-start gap-6">
        <div className="flex min-w-0 flex-[1_1_23.75rem] flex-col gap-4">
          {sentence}
          {suggested}
          {corrections}
        </div>
        <div className="flex min-w-0 flex-[1_1_21.25rem] flex-col gap-4">
          {summary}
          {terms}
        </div>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-4">
      {sentence}
      {summary}
      {terms}
      {corrections}
      {suggested}
    </div>
  );
}
