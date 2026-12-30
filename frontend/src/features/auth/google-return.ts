/** O `?google=` com que o retorno do Google chega ao login. */
export const GOOGLE_RETURNS = ["failed", "suspended", "no_invite"] as const;

export type GoogleReturn = (typeof GOOGLE_RETURNS)[number];
