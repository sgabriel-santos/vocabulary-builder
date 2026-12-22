import type { ReactNode } from "react";

import type { components } from "@/api/schema";
import {
  SPEECH_FORM_LABELS,
  SPEECH_FORM_LEVELS,
  type Language,
  type SpeechForms,
} from "@/features/languages/languages";

type Payload = components["schemas"]["EnrichmentPayloadResponse"];

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="text-muted-foreground text-sm font-bold">{title}</h3>
      {children}
    </section>
  );
}

function WordList({ title, words }: { title: string; words: string[] }) {
  if (words.length === 0) return null;
  return (
    <Section title={title}>
      <ul aria-label={title} className="flex flex-wrap gap-1.5">
        {words.map((word) => (
          <li
            key={word}
            className="bg-card rounded-[10px] border px-2.5 py-1.5 text-sm break-words"
          >
            {word}
          </li>
        ))}
      </ul>
    </Section>
  );
}

function KoreanFields({ forms }: { forms: SpeechForms | null | undefined }) {
  if (!forms) return null;
  const hasPast = SPEECH_FORM_LEVELS.some((level) => forms[`${level}_past`]);
  return (
    <Section title="Formas por nível de fala">
      <table className="bg-card w-full border-separate border-spacing-x-3 border-spacing-y-1 rounded-[0.875rem] border py-1.5 text-left">
        <thead className="text-muted-foreground">
          <tr>
            <th scope="col" className="sr-only">
              Nível
            </th>
            <th scope="col" className="font-normal">
              Presente
            </th>
            {hasPast && (
              <th scope="col" className="font-normal">
                Passado
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {SPEECH_FORM_LEVELS.map((level) => (
            <tr key={level}>
              <th scope="row" className="text-muted-foreground font-normal">
                {SPEECH_FORM_LABELS[level]}
              </th>
              <td className="break-words">{forms[level]}</td>
              {hasPast && <td className="break-words">{forms[`${level}_past`]}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </Section>
  );
}

interface EnrichmentViewProps {
  payload: Payload;
  language: Language;
  /** Frase de exemplo, no cartão do primeiro sentido. */
  example?: ReactNode;
  /** Ação de edição, ao fim do conteúdo. */
  footer?: ReactNode;
}

/** Aba "Sentidos". No desktop são duas colunas; no celular, `order` intercala as duas. */
export function EnrichmentView({ payload, language, example, footer }: EnrichmentViewProps) {
  return (
    <div className="flex flex-col gap-3.5 lg:flex-row lg:flex-wrap lg:items-start lg:gap-6">
      <div className="contents lg:flex lg:min-w-0 lg:flex-[1.5_1_25rem] lg:flex-col lg:gap-4">
        <ol aria-label="Sentidos" className="order-1 flex flex-col gap-3.5">
          {payload.senses.map((sense, index) => (
            <li key={index} className="bg-card flex flex-col gap-1.5 rounded-xl border p-4">
              <p className="text-muted-foreground text-xs font-bold tracking-[0.05em] uppercase">
                Sentido {index + 1} · {sense.part_of_speech}
              </p>
              <p className="text-[1.0625rem] leading-normal break-words">
                {sense.display_definition}
              </p>
              <p className="text-muted-foreground text-[0.9375rem] break-words">
                {sense.translation_pt}
              </p>
              {index === 0 && example}
            </li>
          ))}
        </ol>

        {payload.common_confusions.length > 0 && (
          <section className="bg-warning-soft order-3 flex flex-col gap-1 rounded-[0.875rem] px-4 py-3.5">
            <h3 className="text-warning-text text-sm font-bold">Cuidado com a confusão</h3>
            <ul className="flex flex-col gap-2 text-[0.9375rem] leading-normal">
              {payload.common_confusions.map((confusion) => (
                <li key={confusion.term} className="break-words">
                  <b>{confusion.term}:</b> {confusion.explanation_pt}
                </li>
              ))}
            </ul>
          </section>
        )}

        {footer && <div className="order-4">{footer}</div>}
      </div>

      <div className="order-2 flex flex-col gap-3.5 empty:hidden lg:min-w-0 lg:flex-[1_1_17.5rem] lg:gap-4">
        {language === "ko" ? (
          <KoreanFields forms={payload.speech_forms} />
        ) : (
          <WordList title="Formas" words={payload.inflections ?? []} />
        )}
        <WordList title="Colocações" words={payload.collocations} />
        <WordList title="Sinônimos" words={payload.synonyms} />
        <WordList title="Antônimos" words={payload.antonyms} />
      </div>
    </div>
  );
}
