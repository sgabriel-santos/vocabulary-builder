import { fetchClient } from "@/api/client";
import { REMINDER_TAG } from "@/lib/reminder";

import { clearMarker, getMarker, setMarker } from "./marker";

export type DeviceStatus = "computer" | "unsupported" | "blocked" | "active" | "inactive";
export type ActivationResult = "active" | "denied" | "dismissed" | "failed";

const READY_TIMEOUT_MS = 10_000;
const OPERATION_TIMEOUT_MS = 20_000;
const LOGOUT_TIMEOUT_MS = 2_000;

let activation = new AbortController();
let logoutCount = 0;
// Uma operação de assinatura por vez: o toque e a sincronização podem chegar juntos.
let queue: Promise<unknown> = Promise.resolve();

/** O sinal aborta com `cancel` ou no fim do prazo: uma operação travada não prende a fila. */
function enqueue<T>(
  operation: (signal: AbortSignal) => Promise<T>,
  cancel?: AbortSignal,
): Promise<T> {
  const result = queue.then(async () => {
    const expired = new AbortController();
    const signal = cancel ? AbortSignal.any([cancel, expired.signal]) : expired.signal;
    try {
      return await withTimeout(operation(signal), OPERATION_TIMEOUT_MS);
    } finally {
      expired.abort();
    }
  });
  queue = result.catch(() => undefined);
  return result;
}

export function isPhoneOrTablet(): boolean {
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
export function registerDevice(
  publicKey: string,
  activate: boolean,
  cancel?: AbortSignal,
): Promise<void> {
  const session = logoutCount;
  return enqueue(async (signal) => {
    signal.throwIfAborted();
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
    signal.throwIfAborted();
    const { endpoint, keys } = subscription.toJSON();
    await fetchClient.PUT("/api/v1/reminders/device", {
      body: {
        endpoint: endpoint ?? "",
        p256dh: keys?.p256dh ?? "",
        auth: keys?.auth ?? "",
        activate,
      },
      signal,
    });
  }, cancel);
}

/** Cancela a ativação em andamento, em qualquer etapa, e abre a próxima. */
function restartActivation(): AbortSignal {
  activation.abort();
  activation = new AbortController();
  return activation.signal;
}

/** Precisa ser chamada direto no toque: o pedido do sistema não aceita um `await` antes. */
export async function activateDevice(userId: string, publicKey: string): Promise<ActivationResult> {
  const signal = restartActivation();
  setMarker({ userId, state: "pending" });
  try {
    const permission = await Notification.requestPermission();
    if (signal.aborted) return "dismissed";
    if (permission === "denied") {
      clearMarker();
      return "denied";
    }
    // Sem resposta: o marcador fica, e a sincronização registra se a permissão vier depois.
    if (permission === "default") return "dismissed";
    await registerDevice(publicKey, true, signal);
    setMarker({ userId, state: "active" });
    return "active";
  } catch {
    return signal.aborted ? "dismissed" : "failed";
  }
}

/** "Agora não" ou desligar: nem a permissão dada depois nem um registro em andamento ligam. */
export function cancelActivation(): void {
  restartActivation();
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
  const { signal } = activation;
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
  // Recusou ou desligou esperando a chave.
  if (activate && signal.aborted) return false;
  await registerDevice(publicKey, activate, activate ? signal : undefined);
  if (activate) setMarker({ userId, state: "active" });
  return activate;
}

/** O servidor já apaga o aparelho com a sessão; isto não pode impedir a saída. */
export async function unsubscribeOnLogout(): Promise<void> {
  logoutCount += 1;
  // Um pedido do sistema ainda aberto não pode registrar na sessão seguinte; o marcador fica.
  restartActivation();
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
