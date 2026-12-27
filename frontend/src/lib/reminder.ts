// Contrato entre o service worker e o app: só o que os dois lados precisam, sem DOM.

export const REMINDER_TAG = "reminder";
export const OPEN_REMINDER = "OPEN_REMINDER";

const DESTINATIONS = ["/capture", "/review", "/practice", "/"] as const;

export type ReminderDestination = (typeof DESTINATIONS)[number];

export function safeDestination(value: unknown): ReminderDestination {
  return DESTINATIONS.find((destination) => destination === value) ?? "/";
}
