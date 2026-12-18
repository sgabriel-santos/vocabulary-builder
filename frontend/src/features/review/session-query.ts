import { $api } from "@/api/client";
import type { components } from "@/api/schema";

type Schemas = components["schemas"];

/** O openapi-fetch entrega as tuplas (`highlight`) como `number[]`. */
type LooseFront = (Omit<Schemas["CardFront"], "highlight"> & { highlight: number[] | null }) | null;
export type RecognitionExercise = Omit<Schemas["RecognitionExercise"], "front"> & {
  front: LooseFront;
};
export type MultipleChoiceExercise = Omit<Schemas["MultipleChoiceExercise"], "front"> & {
  front: LooseFront;
};
export type ListeningExercise = Schemas["ListeningExercise"];
export type GapExercise = Omit<Schemas["GapExercise"], "translation_highlight"> & {
  translation_highlight: number[] | null;
};
export type ReviewExercise =
  RecognitionExercise | MultipleChoiceExercise | ListeningExercise | GapExercise;

export type ReviewCard = Omit<Schemas["ReviewCard"], "exercise"> & { exercise: ReviewExercise };

/** Resposta do `reveal`: verso do cartão e, conforme o exercício, o resultado e a sugerida. */
export type ExerciseReveal = Omit<Schemas["ExerciseRevealResponse"], "front"> & {
  front: LooseFront;
};

/** Cartão de reconhecimento achatado: o formato que `CardFront` e `CardBack` consomem. */
export type RecognitionCard = Omit<ReviewCard, "exercise"> & Omit<RecognitionExercise, "type">;

export interface ReviewSessionData {
  summary: Schemas["SessionSummarySchema"];
  card: ReviewCard | null;
  upcoming_audio: Schemas["AudioRefOut"][];
}

export const SESSION_KEY = ["get", "/api/v1/review/session"] as const;

/** Mesma consulta na navegação ("Revisar · N"), na tela "Revisar" e na sessão. */
export const reviewSessionQueryOptions = (extend = false) =>
  $api.queryOptions("get", "/api/v1/review/session", { params: { query: { extend } } });
