import { OPEN_REMINDER, safeDestination, type ReminderDestination } from "@/lib/reminder";

/** Toque num aviso com o app já aberto: o service worker pede a navegação ao router. */
export function listenForReminderTaps(navigate: (to: ReminderDestination) => void): void {
  if (!("serviceWorker" in navigator)) return;
  navigator.serviceWorker.addEventListener("message", (event: MessageEvent) => {
    const data = event.data as { type?: unknown; url?: unknown } | null;
    if (data?.type === OPEN_REMINDER) navigate(safeDestination(data.url));
  });
}
