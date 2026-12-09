import type { components } from "@/api/schema";

type DrawnTerm = components["schemas"]["DrawnTermOut"];
type Attempt = components["schemas"]["AttemptOut"];
type AudioRef = components["schemas"]["AudioRefOut"];
type RoundDetail = components["schemas"]["RoundDetailOut"];

export const ROUND_ID = "33333333-3333-4333-8333-333333333333";
export const ATTEMPT_ID = "44444444-4444-4444-8444-444444444444";
export const CLIP_ID = "55555555-5555-4555-8555-555555555555";

/** Id determinístico do termo `n` (1..99). */
export function termId(n: number): string {
  const suffix = String(n).padStart(2, "0");
  return `aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa${suffix}`;
}

export function drawnTerm(n: number, overrides: Partial<DrawnTerm> = {}): DrawnTerm {
  return {
    id: termId(n),
    text: `term ${String(n)}`,
    senses: [
      {
        part_of_speech: "verb",
        definition_en: `definition ${String(n)}`,
        translation_pt: `tradução ${String(n)}`,
      },
    ],
    ...overrides,
  };
}

export function drawResult(terms: DrawnTerm[], eligibleCount = terms.length + 5) {
  return { terms, eligible_count: eligibleCount };
}

export function readyAudio(clipId = CLIP_ID): AudioRef {
  return { status: "ready", clip_id: clipId };
}

export function attempt(overrides: Partial<Attempt> = {}): Attempt {
  return {
    id: ATTEMPT_ID,
    created_at: "2026-12-09T12:00:00Z",
    text: "I gived up because I was grumpy",
    evaluation: {
      terms: [
        {
          term: 1,
          term_text: "term 1",
          verdict: "awkward",
          sense_used: "to stop trying",
          explanation_pt: "Passado irregular: gave up.",
        },
        {
          term: 2,
          term_text: "term 2",
          verdict: "good",
          sense_used: "irritado",
          explanation_pt: null,
        },
        {
          term: 3,
          term_text: "term 3",
          verdict: "wrong",
          sense_used: null,
          explanation_pt: "O termo não aparece no texto.",
        },
      ],
      corrections: [
        { original: "gived up", corrected: "gave up", explanation_pt: "Passado irregular." },
      ],
      suggested_text: "I gave up because I was grumpy.",
      naturalness: "awkward",
      comment_pt: "Boa ideia, só ajuste o passado.",
    },
    suggested_audio: readyAudio(),
    recording: null,
    ...overrides,
  };
}

export function submitResult(overrides: Partial<Attempt> = {}, roundId = ROUND_ID) {
  return { round_id: roundId, attempt: attempt(overrides) };
}

export function roundDetail(attempts: Attempt[], roundId = ROUND_ID): RoundDetail {
  return {
    id: roundId,
    created_at: "2026-12-09T12:00:00Z",
    terms: [1, 2, 3].map((n) => ({ position: n, term_id: termId(n), text: `term ${String(n)}` })),
    attempts,
  };
}

type RoundSummary = components["schemas"]["RoundSummaryOut"];

/** Rodada `n` do histórico (id determinístico). */
export function roundSummary(n: number, overrides: Partial<RoundSummary> = {}): RoundSummary {
  const suffix = String(n).padStart(2, "0");
  return {
    id: `bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb${suffix}`,
    created_at: "2026-12-09T12:00:00Z",
    terms: [1, 2].map((t) => ({ position: t, term_id: termId(t), text: `term ${String(t)}` })),
    last_attempt: { text: `sentence ${String(n)}`, naturalness: "natural" },
    attempt_count: 1,
    ...overrides,
  };
}
