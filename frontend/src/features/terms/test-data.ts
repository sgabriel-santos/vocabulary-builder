import type { components } from "@/api/schema";

type TermDetail = components["schemas"]["TermDetailResponse"];
type Occurrence = components["schemas"]["OccurrenceResponse"];
type Payload = components["schemas"]["EnrichmentPayloadResponse"];
type Enrichment = components["schemas"]["EnrichmentResponse"];
type Sentence = components["schemas"]["SentenceResponse"];
type AudioRef = components["schemas"]["AudioRefOut"];

export const TERM_ID = "01900000-0000-7000-8000-000000000001";
export const OTHER_TERM_ID = "01900000-0000-7000-8000-000000000009";

export function audioRef(n: number, status: AudioRef["status"] = "ready"): AudioRef {
  return { status, clip_id: `01900000-0000-7000-8000-3000000000${String(n).padStart(2, "0")}` };
}

export function occurrence(n: number, overrides: Partial<Occurrence> = {}): Occurrence {
  return {
    id: `01900000-0000-7000-8000-1000000000${String(n).padStart(2, "0")}`,
    original_text: "Give up",
    context_sentence: null,
    source_url: null,
    source_timestamp_seconds: null,
    captured_at: "2026-03-05T12:30:00Z",
    sense_index: null,
    context_audio: null,
    context_translation: null,
    source_text_pt: null,
    source_distinction_pt: null,
    ...overrides,
  };
}

export function termDetail(overrides: Partial<TermDetail> = {}): TermDetail {
  return {
    id: TERM_ID,
    language: "en",
    text: "give up",
    notes: null,
    created_at: "2026-03-01T12:00:00Z",
    occurrences: [],
    status: "ready",
    ai_block: null,
    enrichment: null,
    sentences: [],
    merge_proposal: null,
    new_context_pending: false,
    spelling_corrected_from: null,
    text_confirmed: false,
    review: null,
    audio: null,
    practice_rounds: [],
    ...overrides,
  };
}

export function payload(overrides: Partial<Payload> = {}): Payload {
  return {
    canonical_form: "give up",
    term_type: "phrasal_verb",
    pronunciation: "/ɡɪv ˈʌp/",
    senses: [
      {
        part_of_speech: "phrasal verb",
        definition: "to stop trying to do something",
        display_definition: "to stop trying to do something",
        translation_pt: "desistir",
        is_common: true,
      },
      {
        part_of_speech: "phrasal verb",
        definition: "to stop a habit",
        display_definition: "to stop a habit",
        translation_pt: "largar (um hábito)",
        is_common: true,
      },
    ],
    inflections: ["gives up", "gave up", "given up", "giving up"],
    register: "neutral",
    cefr_level: "B1",
    frequency: "very_common",
    collocations: ["give up hope", "never give up"],
    synonyms: ["quit"],
    antonyms: ["persist"],
    common_confusions: [{ term: "give in", explanation_pt: "Give in é ceder a uma pressão." }],
    ...overrides,
  };
}

export function enrichment(overrides: Partial<Enrichment> = {}): Enrichment {
  return {
    payload: payload(),
    edited_by_user: false,
    canonical_form: "give up",
    ...overrides,
  };
}

export function sentence(n: number, overrides: Partial<Sentence> = {}): Sentence {
  return {
    id: `01900000-0000-7000-8000-2000000000${String(n).padStart(2, "0")}`,
    text: `Sentence ${String(n)}.`,
    translation_pt: `Frase ${String(n)}.`,
    origin: "ai_generated",
    audio: null,
    ...overrides,
  };
}
