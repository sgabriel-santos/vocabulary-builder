import type { components } from "@/api/schema";

type TermDetail = components["schemas"]["TermDetailResponse"];
type Occurrence = components["schemas"]["OccurrenceResponse"];

export const TERM_ID = "01900000-0000-7000-8000-000000000001";
export const OTHER_TERM_ID = "01900000-0000-7000-8000-000000000009";

export function occurrence(n: number, overrides: Partial<Occurrence> = {}): Occurrence {
  return {
    id: `01900000-0000-7000-8000-1000000000${String(n).padStart(2, "0")}`,
    original_text: "Give up",
    context_sentence: null,
    source_url: null,
    source_timestamp_seconds: null,
    captured_at: "2026-03-05T12:30:00Z",
    sense_index: null,
    ...overrides,
  };
}

export function termDetail(overrides: Partial<TermDetail> = {}): TermDetail {
  return {
    id: TERM_ID,
    text: "give up",
    notes: null,
    created_at: "2026-03-01T12:00:00Z",
    occurrences: [],
    status: "ready",
    enrichment: null,
    sentences: [],
    merge_proposal: null,
    new_context_pending: false,
    spelling_corrected_from: null,
    text_confirmed: false,
    ...overrides,
  };
}
