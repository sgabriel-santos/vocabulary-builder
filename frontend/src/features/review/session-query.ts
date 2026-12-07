import { $api } from "@/api/client";
import type { components } from "@/api/schema";

type Schemas = components["schemas"];

/** O openapi-fetch entrega a tupla `highlight` como `number[]`. */
export type ReviewCard = Omit<Schemas["ReviewCard"], "front"> & {
  front: (Omit<Schemas["CardFront"], "highlight"> & { highlight: number[] | null }) | null;
};

export interface ReviewSessionData {
  summary: Schemas["SessionSummarySchema"];
  card: ReviewCard | null;
  upcoming_audio: Schemas["AudioRefOut"][];
}

export const SESSION_KEY = ["get", "/api/v1/review/session"] as const;

/** Mesma consulta na navegação ("Revisar · N"), na tela "Revisar" e na sessão. */
export const reviewSessionQueryOptions = (extend = false) =>
  $api.queryOptions("get", "/api/v1/review/session", { params: { query: { extend } } });
