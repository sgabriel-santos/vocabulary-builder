import { textLength } from "@/lib/ime";

export const ATTEMPT_TEXT_MAX = 400;

/** RF-007: 1 a 400 caracteres depois do `trim` (o servidor confere de novo). */
export function isValidAttemptText(text: string): boolean {
  const length = textLength(text.trim());
  return length >= 1 && length <= ATTEMPT_TEXT_MAX;
}
