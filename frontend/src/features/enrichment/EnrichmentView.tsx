import type { ReactNode } from "react";

import type { components } from "@/api/schema";
import { Badge } from "@/components/ui/badge";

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

export function EnrichmentView({ payload }: { payload: Payload }) {
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2">
        {payload.pronunciation && (
          <span className="font-mono text-sm">{payload.pronunciation}</span>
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
              <p className="break-words">{sense.definition}</p>
              <Reveal>{sense.translation_pt}</Reveal>
            </li>
          ))}
        </ol>
      </Section>

      <WordList title="Formas" words={payload.inflections ?? []} />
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
