import type { components } from "@/api/schema";
import { Badge } from "@/components/ui/badge";

import { Reveal } from "./Reveal";

type Sentence = components["schemas"]["SentenceResponse"];
type Occurrence = components["schemas"]["OccurrenceResponse"];

interface SentenceListProps {
  sentences: Sentence[];
  occurrences: Occurrence[];
}

/** Frases da IA, próprias e de contexto juntas (RF-008); as de contexto continuam na ocorrência. */
export function SentenceList({ sentences, occurrences }: SentenceListProps) {
  const contexts = occurrences.filter((occurrence) => occurrence.context_sentence);
  if (sentences.length === 0 && contexts.length === 0) return null;

  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">Frases</h2>
      <ul className="space-y-3">
        {sentences.map((sentence) => (
          <li key={sentence.id} className="space-y-1">
            <p className="break-words">
              {sentence.text}
              {sentence.origin === "user_written" && (
                <Badge variant="outline" className="ml-2 align-middle">
                  sua frase
                </Badge>
              )}
            </p>
            {sentence.translation_pt && <Reveal>{sentence.translation_pt}</Reveal>}
          </li>
        ))}
        {contexts.map((occurrence) => (
          <li key={occurrence.id}>
            <p className="break-words">
              {occurrence.context_sentence}
              <Badge variant="outline" className="ml-2 align-middle">
                sua frase de contexto
              </Badge>
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}
