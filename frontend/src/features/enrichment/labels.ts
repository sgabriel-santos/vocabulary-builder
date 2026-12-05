import type { components } from "@/api/schema";

type Schemas = components["schemas"];

export const TERM_TYPE_LABELS: Record<Schemas["TermType"], string> = {
  word: "palavra",
  phrasal_verb: "phrasal verb",
  idiom: "expressão idiomática",
  collocation: "colocação",
  slang: "gíria",
  acronym: "sigla",
  other: "outro",
};

export const REGISTER_LABELS: Record<Schemas["Register"], string> = {
  formal: "formal",
  neutral: "neutro",
  informal: "informal",
  slang: "gíria",
  offensive: "ofensivo",
  technical: "técnico",
};

export const FREQUENCY_LABELS: Record<Schemas["Frequency"], string> = {
  very_common: "muito comum",
  common: "comum",
  uncommon: "pouco comum",
  rare: "rara",
};
