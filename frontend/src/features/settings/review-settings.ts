import type { components } from "@/api/schema";
import type { ErrorInfo } from "@/features/terms/error-messages";

type Settings = components["schemas"]["SettingsResponse"];
type ReviewCode = Extract<
  ErrorInfo["code"],
  | "invalid_retention"
  | "invalid_new_per_day"
  | "invalid_reviews_per_day"
  | "invalid_mastered_threshold"
  | "invalid_leech_threshold"
>;

export type ReviewField =
  | "desired_retention"
  | "new_cards_per_day"
  | "reviews_per_day"
  | "mastered_stability_days"
  | "leech_lapses";

export type ReviewInputs = Record<ReviewField, string>;

export interface ReviewValues {
  desired_retention: string;
  new_cards_per_day: number;
  reviews_per_day: number;
  mastered_stability_days: number;
  leech_lapses: number;
}

interface FieldSpec {
  field: ReviewField;
  label: string;
  help: string;
  code: ReviewCode;
  min: number;
  max: number;
  /** Os limites por dia pertencem ao idioma; o resto, ao usuário. */
  scope: "global" | "language";
}

/** Faixas e textos da §2.7 do blueprint; o servidor valida de novo. */
export const REVIEW_FIELDS: readonly FieldSpec[] = [
  {
    field: "desired_retention",
    label: "Retenção desejada",
    help: "Chance de lembrar quando o cartão volta. Mais alta = mais revisões por dia.",
    code: "invalid_retention",
    min: 0.8,
    max: 0.97,
    scope: "global",
  },
  {
    field: "new_cards_per_day",
    label: "Novos por dia",
    help: "Quantos termos novos entram na revisão por dia.",
    code: "invalid_new_per_day",
    min: 0,
    max: 50,
    scope: "language",
  },
  {
    field: "reviews_per_day",
    label: "Revisões por dia",
    help: 'Máximo de revisões por dia; o excedente fica para "Continuar revisando".',
    code: "invalid_reviews_per_day",
    min: 10,
    max: 500,
    scope: "language",
  },
  {
    field: "mastered_stability_days",
    label: "Dias para dominado",
    help: "Força da memória (em dias) a partir da qual o termo conta como dominado.",
    code: "invalid_mastered_threshold",
    min: 14,
    max: 365,
    scope: "global",
  },
  {
    field: "leech_lapses",
    label: "Lapsos para problemático",
    help: "Esquecimentos a partir dos quais o termo é marcado como problemático.",
    code: "invalid_leech_threshold",
    min: 2,
    max: 20,
    scope: "global",
  },
];

const RETENTION_PATTERN = /^\d+(?:[.,]\d{1,2})?$/;
const INTEGER_PATTERN = /^\d+$/;

/** "0,92" ou "0.92" → "0.92"; `undefined` fora do formato ou da faixa. */
export function parseRetention(input: string): string | undefined {
  const value = input.trim();
  if (!RETENTION_PATTERN.test(value)) return undefined;
  const amount = Number(value.replace(",", "."));
  if (amount < 0.8 || amount > 0.97) return undefined;
  return amount.toFixed(2);
}

export function parseIntegerInRange(input: string, min: number, max: number): number | undefined {
  const value = input.trim();
  if (!INTEGER_PATTERN.test(value)) return undefined;
  const amount = Number(value);
  return amount >= min && amount <= max ? amount : undefined;
}

export function reviewInputs(settings: Settings): ReviewInputs {
  return {
    desired_retention: Number(settings.desired_retention).toFixed(2).replace(".", ","),
    new_cards_per_day: String(settings.language.new_cards_per_day),
    reviews_per_day: String(settings.language.reviews_per_day),
    mastered_stability_days: String(settings.mastered_stability_days),
    leech_lapses: String(settings.leech_lapses),
  };
}

/** Valores para o PUT, ou os códigos de erro por campo. */
export function parseReviewInputs(
  inputs: ReviewInputs,
):
  | { values: ReviewValues; errors?: undefined }
  | { values?: undefined; errors: Partial<Record<ReviewField, ReviewCode>> } {
  const errors: Partial<Record<ReviewField, ReviewCode>> = {};
  const parsed: Partial<Record<ReviewField, string | number>> = {};
  for (const spec of REVIEW_FIELDS) {
    const value =
      spec.field === "desired_retention"
        ? parseRetention(inputs[spec.field])
        : parseIntegerInRange(inputs[spec.field], spec.min, spec.max);
    if (value === undefined) errors[spec.field] = spec.code;
    else parsed[spec.field] = value;
  }
  if (Object.keys(errors).length > 0) return { errors };
  return { values: parsed as unknown as ReviewValues };
}
