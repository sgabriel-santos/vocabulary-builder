import type { components } from "@/api/schema";

export type AiBlock = components["schemas"]["AiBlock"];
type LimitContext = "terms" | "term" | "practice" | "retry";

export const LIMIT_TITLES: Record<AiBlock, string> = {
  daily_limit: "Você atingiu o limite diário de uso da IA",
  paused: "A IA está em pausa por enquanto",
};

export const LIMIT_DESCRIPTIONS: Record<LimitContext, Record<AiBlock, string>> = {
  terms: {
    daily_limit: "Seus termos novos ficam prontos a partir de amanhã.",
    paused: "Seus termos estão guardados e as revisões continuam.",
  },
  term: {
    daily_limit: "Este termo fica pronto a partir de amanhã.",
    paused: "Este termo está guardado e fica pronto quando a IA voltar.",
  },
  practice: {
    daily_limit: "A prática volta amanhã.",
    paused: "A prática volta em breve.",
  },
  retry: {
    daily_limit: "Tente de novo amanhã.",
    paused: "Tente de novo mais tarde.",
  },
};

/** O bloqueio por trás do código de erro da API; `undefined` para os outros erros. */
export function limitBlock(code: string | undefined): AiBlock | undefined {
  if (code === "daily_limit_reached") return "daily_limit";
  if (code === "ai_paused") return "paused";
  return undefined;
}
