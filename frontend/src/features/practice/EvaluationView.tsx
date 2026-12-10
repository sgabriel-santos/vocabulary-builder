import { useId, type ReactNode } from "react";

import type { components } from "@/api/schema";
import { RetryAudioButton } from "@/features/audio/RetryAudioButton";
import { SentenceAudio } from "@/features/audio/SentenceAudio";

import { NATURALNESS_LABELS, VERDICT_LABELS, VERDICT_MARKS } from "./labels";

type Evaluation = components["schemas"]["EvaluationOut"];
type AudioRef = components["schemas"]["AudioRefOut"];

interface EvaluationViewProps {
  evaluation: Evaluation;
  suggestedAudio: AudioRef;
  onAudioRefresh: () => Promise<unknown>;
  /** Gravação da tentativa exibida (só na tela de prática). */
  recordingSlot?: ReactNode;
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="space-y-2">
      <h3 id={headingId} className="font-semibold">
        {title}
      </h3>
      {children}
    </section>
  );
}

/** Avaliação na ordem da RF-008: por termo, correções, versão sugerida, naturalidade. */
export function EvaluationView({
  evaluation,
  suggestedAudio,
  onAudioRefresh,
  recordingSlot,
}: EvaluationViewProps) {
  return (
    <div className="space-y-5">
      <Block title="Por termo">
        <ul className="space-y-2">
          {evaluation.terms.map((assessment) => (
            <li key={assessment.term} className="space-y-0.5">
              <p className="break-words">
                <span role="img" aria-label={VERDICT_LABELS[assessment.verdict]} className="mr-2">
                  {VERDICT_MARKS[assessment.verdict]}
                </span>
                <span className="font-medium">{assessment.term_text}</span>
                {assessment.sense_used && (
                  <span className="text-muted-foreground"> · {assessment.sense_used}</span>
                )}
              </p>
              {assessment.explanation_pt && (
                <p className="text-muted-foreground text-sm break-words">
                  {assessment.explanation_pt}
                </p>
              )}
            </li>
          ))}
        </ul>
      </Block>

      <Block title="Correções">
        {evaluation.corrections.length === 0 ? (
          <p className="text-muted-foreground">Nenhuma correção: o texto está correto.</p>
        ) : (
          <ul className="space-y-2">
            {evaluation.corrections.map((correction, index) => (
              <li key={index} className="space-y-0.5">
                <p className="break-words">
                  <del className="text-muted-foreground">{correction.original}</del>
                  {" → "}
                  <ins className="font-medium no-underline">{correction.corrected}</ins>
                </p>
                <p className="text-muted-foreground text-sm break-words">
                  {correction.explanation_pt}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Block>

      <Block title="Versão sugerida">
        <p className="break-words">{evaluation.suggested_text}</p>
        <div className="-ml-2 flex flex-wrap items-center gap-1">
          <SentenceAudio audio={suggestedAudio} label={evaluation.suggested_text} />
          <RetryAudioButton audio={suggestedAudio} onRefresh={onAudioRefresh} />
        </div>
        {recordingSlot}
      </Block>

      <Block title="Naturalidade">
        <p>{NATURALNESS_LABELS[evaluation.naturalness]}</p>
        <p className="text-muted-foreground text-sm break-words">{evaluation.comment_pt}</p>
      </Block>
    </div>
  );
}
