// Estado dos lembretes deste aparelho. Não é credencial: só diz quem aceitou aqui.
const ACCEPTED_KEY = "reminders:accepted";
const OFFERED_KEY = "reminders:offered";

export interface Marker {
  userId: string;
  state: "pending" | "active";
}

/** `localStorage` indisponível ou com valor inválido equivale a vazio. */
function read(key: string): unknown {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null");
  } catch {
    return null;
  }
}

function write(key: string, value: unknown): void {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Sem armazenamento, o aparelho só não lembra a escolha.
  }
}

export function getMarker(): Marker | null {
  const value = read(ACCEPTED_KEY) as Partial<Marker> | null;
  if (typeof value?.userId !== "string") return null;
  if (value.state !== "pending" && value.state !== "active") return null;
  return { userId: value.userId, state: value.state };
}

export function setMarker(marker: Marker): void {
  write(ACCEPTED_KEY, marker);
}

export function clearMarker(): void {
  write(ACCEPTED_KEY, null);
}

function offeredUsers(): string[] {
  const value = read(OFFERED_KEY);
  return Array.isArray(value) ? value.filter((id): id is string => typeof id === "string") : [];
}

export function wasOffered(userId: string): boolean {
  return offeredUsers().includes(userId);
}

export function markOffered(userId: string): void {
  if (!wasOffered(userId)) write(OFFERED_KEY, [...offeredUsers(), userId]);
}
