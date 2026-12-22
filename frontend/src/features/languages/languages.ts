import type { FlagComponent } from "country-flag-icons/react/3x2";
import KR from "country-flag-icons/react/3x2/KR";
import US from "country-flag-icons/react/3x2/US";

import type { components } from "@/api/schema";

export type Language = components["schemas"]["Language"];
export type LanguagesOut = components["schemas"]["LanguagesOut"];
export type CefrLevel = components["schemas"]["CefrLevel"];

export const CEFR_LEVELS: readonly CefrLevel[] = ["A1", "A2", "B1", "B2", "C1", "C2"];

export const FLAGS: Record<Language, FlagComponent> = {
  en: US,
  ko: KR,
};

export type SpeechLevel = components["schemas"]["SpeechLevel"];
export type SpeechForms = components["schemas"]["SpeechFormsResponse"];

/** Rótulo curto do verso do cartão. */
export const PRONUNCIATION_SHORT_LABELS: Record<Language, string> = {
  en: "IPA",
  ko: "Romanização",
};

export const PRONUNCIATION_LABELS: Record<Language, string> = {
  en: "Pronúncia (IPA)",
  ko: "Romanização",
};

export const SPEECH_LEVEL_LABELS: Record<SpeechLevel, string> = {
  informal_banmal: "Informal (반말)",
  polite: "Polido (존댓말)",
  honorific: "Honorífico",
};

export const SPEECH_FORM_LEVELS = ["informal", "polite", "formal"] as const;
export type SpeechFormLevel = (typeof SPEECH_FORM_LEVELS)[number];

export const SPEECH_FORM_LABELS: Record<SpeechFormLevel, string> = {
  informal: "Informal (해)",
  polite: "Polido (해요)",
  formal: "Formal (합니다)",
};

// Usado enquanto /languages não carregou, para não exibir o código ("ko") na tela.
const FALLBACK_NAMES: Record<Language, string> = {
  en: "Inglês",
  ko: "Coreano",
};

/** Nome do idioma como a API o devolve (idiomas em estudo e disponíveis). */
export function languageName(code: Language, languages: LanguagesOut | undefined): string {
  const found =
    languages?.studying.find((item) => item.language === code) ??
    languages?.available.find((item) => item.language === code);
  return found?.name ?? FALLBACK_NAMES[code];
}

/** Aviso da captura quando o termo foi salvo num idioma diferente do exibido (aba desatualizada). */
export function savedInNotice(
  savedLanguage: Language,
  languages: LanguagesOut | undefined,
): string | null {
  if (!languages || languages.active === savedLanguage) return null;
  return `Salvo em ${languageName(savedLanguage, languages)}.`;
}
