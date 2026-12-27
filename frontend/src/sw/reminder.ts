import { OPEN_REMINDER, REMINDER_TAG, safeDestination } from "../lib/reminder";

export type ReminderScope = Pick<ServiceWorkerGlobalScope, "clients" | "registration">;

const FALLBACK = { title: "Nexo", body: "Veja por onde continuar.", url: "/" } as const;

function parseReminder(data: PushMessageData | null) {
  try {
    const message = data?.json() as Partial<Record<"title" | "body" | "url", unknown>>;
    if (typeof message.title !== "string" || typeof message.body !== "string") return FALLBACK;
    return { title: message.title, body: message.body, url: safeDestination(message.url) };
  } catch {
    return FALLBACK;
  }
}

function openWindows(sw: ReminderScope) {
  return sw.clients.matchAll({ type: "window", includeUncontrolled: true });
}

export async function showReminder(sw: ReminderScope, data: PushMessageData | null) {
  const windows = await openWindows(sw);
  // Só o app em foco pode esconder: nos outros casos o navegador exige a notificação.
  if (windows.some((window) => window.focused)) return;
  const { title, body, url } = parseReminder(data);
  const options: NotificationOptions & { renotify: boolean } = {
    body,
    lang: "pt-BR",
    icon: "/pwa-192x192.png",
    badge: "/notification-badge-96x96.png",
    tag: REMINDER_TAG,
    renotify: true,
    data: { url },
  };
  await sw.registration.showNotification(title, options);
}

export async function openReminder(sw: ReminderScope, notification: Notification) {
  notification.close();
  const url = safeDestination((notification.data as { url?: unknown } | null)?.url);
  const [open] = await openWindows(sw);
  if (open) {
    try {
      await open.focus();
      open.postMessage({ type: OPEN_REMINDER, url });
      return;
    } catch {
      // Sem permissão para focar: abre outra janela.
    }
  }
  await sw.clients.openWindow(url);
}
