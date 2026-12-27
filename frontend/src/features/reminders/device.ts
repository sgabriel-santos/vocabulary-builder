import { fetchClient } from "@/api/client";
import { REMINDER_TAG } from "@/lib/reminder";

import { clearMarker, getMarker, setMarker } from "./marker";

export type DeviceStatus = "computer" | "unsupported" | "blocked" | "active" | "inactive";
export type ActivationResult = "active" | "denied" | "dismissed" | "failed";

const READY_TIMEOUT_MS = 10_000;
const LOGOUT_TIMEOUT_MS = 2_000;

let activationAttempt = 0;
let logoutCount = 0;
// Uma operação de assinatura por vez: o toque e a sincronização podem chegar juntos.
let queue: Promise<unknown> = Promise.resolve();

function enqueue<T>(operation: () => Promise<T>): Promise<T> {
  const result = queue.then(operation);
  queue = result.catch(() => undefined);
  return result;
}

function isPhoneOrTablet(): boolean {
  const { userAgent, maxTouchPoints } = navigator;
  if (/Android|iPhone|iPad/.test(userAgent)) return true;
  // O iPad moderno se apresenta como Mac.
  return userAgent.includes("Macintosh") && maxTouchPoints > 1;
}

function isSupported(): boolean {
  return "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
}

function withTimeout<T>(promise: Promise<T>, milliseconds: number): Promise<T> {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      reject(new Error("timeout"));
    }, milliseconds);
    promise.then(resolve, reject).finally(() => {
      clearTimeout(timer);
    });
  });
}

async function currentSubscription(): Promise<PushSubscription | null> {
  const registration = await navigator.serviceWorker.getRegistration();
  return (await registration?.pushManager.getSubscription()) ?? null;
}

async function removeSubscription(): Promise<void> {
  if (!("serviceWorker" in navigator)) return;
  await (await currentSubscription())?.unsubscribe();
}

function decodeKey(key: string): Uint8Array<ArrayBuffer> {
  const binary = atob(key.replaceAll("-", "+").replaceAll("_", "/"));
  return Uint8Array.from(binary, (char) => char.charCodeAt(0));
}

function sameKey(current: ArrayBuffer | null, expected: Uint8Array): boolean {
  if (!current) return false;
  const bytes = new Uint8Array(current);
  return bytes.length === expected.length && bytes.every((byte, i) => byte === expected[i]);
}

/** Assina (ou reaproveita a assinatura) e registra o aparelho na sessão atual. */
export function registerDevice(publicKey: string, activate: boolean): Promise<void> {
  const session = logoutCount;
  return enqueue(async () => {
    const { pushManager } = await withTimeout(navigator.serviceWorker.ready, READY_TIMEOUT_MS);
    const key = decodeKey(publicKey);
    let subscription = await pushManager.getSubscription();
    if (subscription && !sameKey(subscription.options.applicationServerKey, key)) {
      await subscription.unsubscribe();
      subscription = null;
    }
    subscription ??= await pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: key,
    });
    // Saiu da conta no meio do caminho: o registro iria para a sessão errada.
    if (session !== logoutCount) {
      await subscription.unsubscribe();
      throw new Error("logged out");
    }
    const { endpoint, keys } = subscription.toJSON();
    await fetchClient.PUT("/api/v1/reminders/device", {
      body: {
        endpoint: endpoint ?? "",
        p256dh: keys?.p256dh ?? "",
        auth: keys?.auth ?? "",
        activate,
      },
    });
  });
}

/** Precisa ser chamada direto no toque: o pedido do sistema não aceita um `await` antes. */
export async function activateDevice(userId: string, publicKey: string): Promise<ActivationResult> {
  const attempt = ++activationAttempt;
  setMarker({ userId, state: "pending" });
  try {
    const permission = await Notification.requestPermission();
    if (attempt !== activationAttempt) return "dismissed";
    if (permission === "denied") {
      clearMarker();
      return "denied";
    }
    // Sem resposta: o marcador fica, e a sincronização registra se a permissão vier depois.
    if (permission === "default") return "dismissed";
    await registerDevice(publicKey, true);
    setMarker({ userId, state: "active" });
    return "active";
  } catch {
    return "failed";
  }
}

/** "Agora não" enquanto o pedido do sistema espera: permissão dada depois não registra nada. */
export function cancelActivation(): void {
  activationAttempt += 1;
  if (getMarker()?.state === "pending") clearMarker();
}

export async function deviceStatus(userId: string): Promise<DeviceStatus> {
  if (!isPhoneOrTablet()) return "computer";
  if (!isSupported()) return "unsupported";
  if (Notification.permission === "denied") return "blocked";
  const marker = getMarker();
  if (Notification.permission !== "granted") return "inactive";
  if (marker?.userId !== userId || marker.state !== "active") return "inactive";
  return (await currentSubscription()) ? "active" : "inactive";
}

/** Ao abrir o app ou mudar a permissão. Devolve `true` se os lembretes foram ligados. */
export async function syncDevice(
  userId: string,
  getPublicKey: () => Promise<string | null>,
): Promise<boolean> {
  if (!isSupported() || Notification.permission !== "granted") return false;
  const session = logoutCount;
  const marker = getMarker();
  if (!marker) return false;
  if (marker.userId !== userId) {
    // O marcador fica: a conta nova precisa aceitar, e a antiga volta sem outra pergunta.
    await enqueue(removeSubscription);
    return false;
  }
  const publicKey = await getPublicKey();
  // Saiu da conta esperando a chave: o registro iria para a sessão errada.
  if (!publicKey || session !== logoutCount) return false;
  const activate = marker.state === "pending";
  await registerDevice(publicKey, activate);
  if (activate) setMarker({ userId, state: "active" });
  return activate;
}

/** O servidor já apaga o aparelho com a sessão; isto não pode impedir a saída. */
export async function unsubscribeOnLogout(): Promise<void> {
  logoutCount += 1;
  // Um pedido do sistema ainda aberto não pode registrar na sessão seguinte; o marcador fica.
  activationAttempt += 1;
  await withTimeout(removeSubscription(), LOGOUT_TIMEOUT_MS).catch(() => undefined);
}

export async function closeReminderNotifications(): Promise<void> {
  if (!("serviceWorker" in navigator)) return;
  const registration = await navigator.serviceWorker.getRegistration();
  const shown = (await registration?.getNotifications({ tag: REMINDER_TAG })) ?? [];
  shown.forEach((notification) => {
    notification.close();
  });
}
