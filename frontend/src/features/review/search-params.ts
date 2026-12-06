import type { SearchSchemaInput } from "@tanstack/react-router";

export interface ReviewSearch {
  extend: boolean;
}

/** `extend` ("Continuar revisando") é opcional para quem navega até a sessão. */
export function validateReviewSearch(
  search: Record<string, unknown> & SearchSchemaInput,
): ReviewSearch {
  return { extend: search.extend === true || search.extend === "true" };
}
