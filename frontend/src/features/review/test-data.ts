import type { components } from "@/api/schema";
import { emptySummary } from "@/test/handlers";

// Tipo do schema (tupla em `highlight`), que é o que os handlers do MSW esperam.
type ReviewCard = components["schemas"]["ReviewCard"];
type FlatRecognition = Omit<ReviewCard, "exercise"> &
  Omit<components["schemas"]["RecognitionExercise"], "type">;

type Summary = ReturnType<typeof emptySummary>;
type AudioRef = components["schemas"]["AudioRefOut"];

export const NO_AUDIO: AudioRef = { status: "generating", clip_id: null };

export const CARD_ID = "11111111-1111-4111-8111-111111111111";
export const TERM_ID = "22222222-2222-4222-8222-222222222222";

export function recognitionCard(overrides: Partial<FlatRecognition> = {}): FlatRecognition {
  return {
    card_id: CARD_ID,
    version: 3,
    term: {
      id: TERM_ID,
      text: "give up",
      language: "en",
      pronunciation: "/ɡɪv ʌp/",
      speech_level: null,
      speech_forms: null,
      audio: NO_AUDIO,
    },
    front: {
      text: "She gave up smoking.",
      highlight: [4, 11],
      kind: "occurrence",
      audio: NO_AUDIO,
    },
    back: {
      highlighted_sense: 0,
      sentence_translation: null,
      reprocess_hint: false,
      senses: [
        {
          index: 0,
          part_of_speech: "phrasal verb",
          definition: "to stop doing something",
          translation_pt: "desistir",
          example: null,
        },
        {
          index: 1,
          part_of_speech: "phrasal verb",
          definition: "to surrender",
          translation_pt: "render-se",
          example: {
            text: "They gave up after a long siege.",
            translation_pt: "Eles se renderam.",
            audio: NO_AUDIO,
          },
        },
      ],
    },
    leech: null,
    intervals: { again: 600, hard: 172800, good: 345600, easy: 777600 },
    ...overrides,
  };
}

/** Cartão da sessão com o exercício de reconhecimento (os campos achatados vão para `exercise`). */
export function reviewCard(overrides: Partial<FlatRecognition> = {}): ReviewCard {
  const { card_id, version, leech, intervals, term, front, back } = recognitionCard(overrides);
  return {
    card_id,
    version,
    leech,
    intervals,
    exercise: { type: "recognition", term, front, back },
  };
}

export function session(card: ReviewCard | null, summary: Partial<Summary> = {}) {
  return {
    summary: {
      ...emptySummary(),
      has_any_card: true,
      goal: { done: 0, total: card ? 1 : 0, remaining: card ? 1 : 0, beyond: 0 },
      total: card ? 1 : 0,
      reviews: card ? 1 : 0,
      ...summary,
    },
    card,
    upcoming_audio: [] as AudioRef[],
  };
}

type ReviewExercise = ReviewCard["exercise"];

function cardWith(exercise: ReviewExercise): ReviewCard {
  const { card_id, version, leech, intervals } = recognitionCard();
  return { card_id, version, leech, intervals, exercise };
}

export function multipleChoiceCard(): ReviewCard {
  const { term, front } = recognitionCard();
  return cardWith({
    type: "multiple_choice",
    term,
    front,
    options: ["desistir", "render-se", "levantar", "esperar"],
  });
}

export function listeningCard(audio: AudioRef = NO_AUDIO): ReviewCard {
  return cardWith({ type: "listening", front_audio: audio });
}

export function revealResponse(
  overrides: Partial<components["schemas"]["ExerciseRevealResponse"]> = {},
): components["schemas"]["ExerciseRevealResponse"] {
  const { term, front, back } = recognitionCard();
  return {
    term,
    front,
    back,
    correct_index: null,
    result: null,
    expected_parts: null,
    suggested_rating: null,
    gap_audio: null,
    ...overrides,
  };
}

const GAP_SENTENCE_ID = "66666666-6666-4666-8666-666666666666";

/** Frase "Don't give it up now" com a lacuna de `blank_count` partes (1 ou 2). */
export function gapCard(blankCount = 2): ReviewCard {
  const segments =
    blankCount === 2
      ? [
          { text: "Don't ", blank: null },
          { text: null, blank: 0 },
          { text: " it ", blank: null },
          { text: null, blank: 1 },
          { text: " now", blank: null },
        ]
      : [
          { text: "She ", blank: null },
          { text: null, blank: 0 },
          { text: " smoking.", blank: null },
        ];
  return cardWith({
    type: "gap",
    gap_sentence_id: GAP_SENTENCE_ID,
    segments,
    blank_count: blankCount,
    translation_pt: "Não desista agora.",
    translation_highlight: [0, 7],
  });
}

export const GAP_ID = GAP_SENTENCE_ID;
