import type { components } from "@/api/schema";
import {
  PRONUNCIATION_LABELS,
  SPEECH_LEVEL_LABELS,
  type Language,
} from "@/features/languages/languages";

import { FREQUENCY_LABELS, REGISTER_LABELS, TERM_TYPE_LABELS } from "./labels";

type Payload = components["schemas"]["EnrichmentPayloadResponse"];

/** Tradução e pronúncia, logo abaixo do termo. */
export function EnrichmentHeadline({
  payload,
  language,
}: {
  payload: Payload;
  language: Language;
}) {
  return (
    <p className="flex flex-wrap items-baseline gap-x-2.5 lg:gap-x-3">
      <span className="font-heading text-primary text-xl font-bold break-words lg:text-2xl">
        {payload.senses[0]?.translation_pt}
      </span>
      {payload.pronunciation && (
        <span className="text-muted-foreground font-ipa text-[0.9375rem] lg:text-[1.0625rem]">
          <span className="sr-only">{PRONUNCIATION_LABELS[language]}: </span>
          <span>{payload.pronunciation}</span>
        </span>
      )}
    </p>
  );
}

export function EnrichmentFacts({ payload }: { payload: Payload }) {
  const facts = [
    ["Tipo", TERM_TYPE_LABELS[payload.term_type]],
    ["Nível", payload.cefr_level],
    ["Registro", REGISTER_LABELS[payload.register]],
    ["Uso", FREQUENCY_LABELS[payload.frequency]],
  ];
  if (payload.speech_level) facts.push(["Fala", SPEECH_LEVEL_LABELS[payload.speech_level]]);

  return (
    <dl className="grid grid-cols-4 gap-1.5 lg:flex lg:flex-wrap">
      {facts.map(([label, value]) => (
        <div
          key={label}
          className="bg-card flex min-w-0 flex-col gap-0.5 rounded-[0.75rem] border px-2 py-2 lg:px-2.5"
        >
          <dt className="text-muted-foreground text-[0.6875rem] font-bold tracking-normal whitespace-nowrap uppercase lg:tracking-[0.05em]">
            {label}
          </dt>
          <dd className="text-sm font-semibold break-words">{value}</dd>
        </div>
      ))}
    </dl>
  );
}
