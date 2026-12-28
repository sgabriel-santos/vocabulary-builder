import type { components } from "@/api/schema";
import { orderTopics } from "@/features/interests/topics";

import { REVIEW_FIELDS, reviewInputs, type ReviewInputs } from "./review-settings";

type Settings = components["schemas"]["SettingsResponse"];

export interface FormValues {
  level: components["schemas"]["CefrLevel"];
  interests: string;
  topics: string[];
  review: ReviewInputs;
  autoplayTerm: boolean;
  autoplaySentence: boolean;
  soundEffects: boolean;
  reminders: boolean;
  reminderTime: string;
}

export function formValues(settings: Settings): FormValues {
  return {
    level: settings.language.cefr_level,
    interests: settings.interests ?? "",
    topics: orderTopics(settings.interest_topics),
    review: reviewInputs(settings),
    autoplayTerm: settings.autoplay_term,
    autoplaySentence: settings.autoplay_sentence,
    soundEffects: settings.sound_effects,
    reminders: settings.reminders_enabled,
    reminderTime: settings.reminder_time,
  };
}

// Os temas estão sempre na ordem da tela (`orderTopics`).
const sameTopics = (a: string[], b: string[]) => a.join() === b.join();

export function isDirty(values: FormValues, saved: FormValues): boolean {
  return (
    values.level !== saved.level ||
    values.interests !== saved.interests ||
    !sameTopics(values.topics, saved.topics) ||
    values.autoplayTerm !== saved.autoplayTerm ||
    values.autoplaySentence !== saved.autoplaySentence ||
    values.soundEffects !== saved.soundEffects ||
    values.reminders !== saved.reminders ||
    values.reminderTime !== saved.reminderTime ||
    REVIEW_FIELDS.some(({ field }) => values.review[field] !== saved.review[field])
  );
}

/** Aplica a resposta do salvamento sem desfazer o que foi editado depois do envio. */
export function mergeSaved(current: FormValues, sent: FormValues, saved: FormValues): FormValues {
  const pick = <T>(now: T, before: T, after: T) => (now === before ? after : now);
  const review = { ...saved.review };
  for (const { field } of REVIEW_FIELDS) {
    review[field] = pick(current.review[field], sent.review[field], saved.review[field]);
  }
  return {
    level: pick(current.level, sent.level, saved.level),
    interests: pick(current.interests, sent.interests, saved.interests),
    topics: sameTopics(current.topics, sent.topics) ? saved.topics : current.topics,
    review,
    autoplayTerm: pick(current.autoplayTerm, sent.autoplayTerm, saved.autoplayTerm),
    autoplaySentence: pick(current.autoplaySentence, sent.autoplaySentence, saved.autoplaySentence),
    soundEffects: pick(current.soundEffects, sent.soundEffects, saved.soundEffects),
    reminders: pick(current.reminders, sent.reminders, saved.reminders),
    reminderTime: pick(current.reminderTime, sent.reminderTime, saved.reminderTime),
  };
}
