import type { components } from "@/api/schema";

import { http } from "./handlers";
import { server } from "./server";

export const PUBLIC_KEY = "AQID"; // bytes 1, 2, 3
export const USER_ID = "user-1";

type Reminders = components["schemas"]["RemindersResponse"];

const ANDROID = "Mozilla/5.0 (Linux; Android 15) AppleWebKit/537.36 Chrome/140 Mobile";

function fakeSubscription(key: number[], onUnsubscribe: () => void) {
  return {
    options: { applicationServerKey: new Uint8Array(key).buffer },
    unsubscribe: vi.fn(() => {
      onUnsubscribe();
      return Promise.resolve(true);
    }),
    toJSON: () => ({
      endpoint: `https://fcm.googleapis.com/${key.join("-")}`,
      keys: { p256dh: "p256dh", auth: "auth" },
    }),
  };
}

interface Options {
  permission?: NotificationPermission;
  userAgent?: string;
  /** Chave da assinatura que já existe no aparelho. */
  subscribedWith?: number[];
}

/** APIs de push do navegador, que o jsdom não tem. Desfazer com `removeFakePush`. */
export function installFakePush(options: Options = {}) {
  let subscription: ReturnType<typeof fakeSubscription> | null = null;
  const create = (key: number[]) =>
    fakeSubscription(key, () => {
      subscription = null;
    });
  if (options.subscribedWith) subscription = create(options.subscribedWith);

  const notification = {
    permission: options.permission ?? "default",
    requestPermission: vi.fn(() => Promise.resolve(notification.permission)),
  };
  const pushManager = {
    getSubscription: vi.fn(() => Promise.resolve(subscription)),
    subscribe: vi.fn((init: { applicationServerKey: Uint8Array }) => {
      subscription = create([...init.applicationServerKey]);
      return Promise.resolve(subscription);
    }),
  };
  const shown = [{ close: vi.fn() }];
  const registration = {
    pushManager,
    getNotifications: vi.fn(() => Promise.resolve(shown)),
  };
  const container = Object.assign(new EventTarget(), {
    ready: Promise.resolve(registration),
    getRegistration: vi.fn(() => Promise.resolve(registration)),
  });
  const status = new EventTarget();
  const watch = vi.spyOn(status, "addEventListener");

  vi.stubGlobal("Notification", notification);
  vi.stubGlobal("PushManager", vi.fn());
  Object.defineProperty(navigator, "serviceWorker", { configurable: true, value: container });
  Object.defineProperty(navigator, "permissions", {
    configurable: true,
    value: { query: () => Promise.resolve(status) },
  });
  vi.spyOn(navigator, "userAgent", "get").mockReturnValue(options.userAgent ?? ANDROID);

  return {
    notification,
    pushManager,
    registration,
    container,
    shown,
    /** Chamado quando o app passa a observar a permissão. */
    watchPermission: watch,
    subscription: () => subscription,
    /** Permissão mudada fora do app (nas configurações do navegador). */
    changePermission(permission: NotificationPermission) {
      notification.permission = permission;
      status.dispatchEvent(new Event("change"));
    },
  };
}

export function removeFakePush() {
  Reflect.deleteProperty(navigator, "serviceWorker");
  Reflect.deleteProperty(navigator, "permissions");
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  localStorage.clear();
}

/** Captura os registros de aparelho enviados à API. */
export function serveDeviceRegistration() {
  const sent: { activate: boolean; endpoint: string }[] = [];
  server.use(
    http.put("/api/v1/reminders/device", async ({ request, response }) => {
      sent.push(await request.json());
      return response(200).json({
        status: "on",
        reminder_time: "19:00",
        offer: null,
        first_word_available: false,
        next_reminder: "today",
        time_zone: "America/Sao_Paulo",
        vapid_public_key: PUBLIC_KEY,
      });
    }),
  );
  return sent;
}

/** Sessão e lembretes como a API responde; a chave pública faz a tela mostrá-los. */
export function serveReminders(overrides: Partial<Reminders> = {}) {
  server.use(
    http.get("/api/v1/auth/me", ({ response }) =>
      response(200).json({ id: USER_ID, email: "ana@example.com" }),
    ),
    http.get("/api/v1/reminders", ({ response }) =>
      response(200).json({
        status: "never",
        reminder_time: "19:00",
        offer: null,
        first_word_available: true,
        next_reminder: "today",
        time_zone: "America/Sao_Paulo",
        vapid_public_key: PUBLIC_KEY,
        ...overrides,
      }),
    ),
  );
}
