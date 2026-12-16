import type { ReactNode } from "react";

import type { components } from "@/api/schema";
import { Badge } from "@/components/ui/badge";
import {
  PRONUNCIATION_LABELS,
  SPEECH_FORM_LABELS,
  SPEECH_FORM_LEVELS,
  SPEECH_LEVEL_LABELS,
  type Language,
  type SpeechForms,
} from "@/features/languages/languages";

import { FREQUENCY_LABELS, REGISTER_LABELS, TERM_TYPE_LABELS } from "./labels";
import { Reveal } from "./Reveal";

type Payload = components["schemas"]["EnrichmentPayloadResponse"];

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h3 className="text-muted-foreground text-sm font-medium">{title}</h3>
      {children}
    </section>
  );
}

function WordList({ title, words }: { title: string; words: string[] }) {
  if (words.length === 0) return null;
  return (
    <Section title={title}>
      <p className="break-words">{words.join(", ")}</p>
    </Section>
  );
}

function EnglishFields({ payload }: { payload: Payload }) {
  return <WordList title="Formas" words={payload.inflections ?? []} />;
}

function KoreanFields({ forms }: { forms: SpeechForms | null | undefined }) {
  if (!forms) return null;
  const hasPast = SPEECH_FORM_LEVELS.some((level) => forms[`${level}_past`]);
  return (
    <Section title="Formas por nível de fala">
      <table className="w-full text-left">
        <thead className="text-muted-foreground text-sm">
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
              <th scope="row" className="text-muted-foreground pr-4 text-sm font-normal">
                {SPEECH_FORM_LABELS[level]}
              </th>
              <td className="pr-4 break-words">{forms[level]}</td>
              {hasPast && <td className="break-words">{forms[`${level}_past`]}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </Section>
  );
}

export function EnrichmentView({ payload, language }: { payload: Payload; language: Language }) {
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        {payload.pronunciation && (
          <span className="text-sm">
            <span className="text-muted-foreground">{PRONUNCIATION_LABELS[language]}: </span>
            <span className="font-mono">{payload.pronunciation}</span>
          </span>
        )}
        {payload.speech_level && (
          <Badge variant="outline" title="Nível de fala">
            {SPEECH_LEVEL_LABELS[payload.speech_level]}
          </Badge>
        )}
        <Badge variant="secondary">{TERM_TYPE_LABELS[payload.term_type]}</Badge>
        <Badge variant="outline" title="Nível CEFR">
          {payload.cefr_level}
        </Badge>
        <Badge variant="outline" title="Registro">
          {REGISTER_LABELS[payload.register]}
        </Badge>
        <Badge variant="outline" title="Frequência">
          {FREQUENCY_LABELS[payload.frequency]}
        </Badge>
      </div>

      <Section title="Sentidos">
        <ol className="space-y-3">
          {payload.senses.map((sense, index) => (
            <li key={index} className="space-y-1">
              <p className="text-muted-foreground text-xs">
                Sentido {index + 1} · {sense.part_of_speech}
              </p>
              <p className="break-words">{sense.display_definition}</p>
              <Reveal>{sense.translation_pt}</Reveal>
            </li>
          ))}
        </ol>
      </Section>

      {language === "ko" ? (
        <KoreanFields forms={payload.speech_forms} />
      ) : (
        <EnglishFields payload={payload} />
      )}
      <WordList title="Colocações" words={payload.collocations} />
      <WordList title="Sinônimos" words={payload.synonyms} />
      <WordList title="Antônimos" words={payload.antonyms} />

      {payload.common_confusions.length > 0 && (
        <Section title="Confusões comuns">
          <ul className="space-y-2">
            {payload.common_confusions.map((confusion) => (
              <li key={confusion.term} className="break-words">
                <span className="font-medium">{confusion.term}</span>: {confusion.explanation_pt}
              </li>
            ))}
          </ul>
        </Section>
      )}
    </div>
  );
}
