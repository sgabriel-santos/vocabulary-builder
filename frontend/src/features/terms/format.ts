const pad = (n: number) => String(n).padStart(2, "0");

/** 222 → "3:42"; 3725 → "1:02:05". */
export function formatTimestamp(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  return h > 0 ? `${String(h)}:${pad(m)}:${pad(s)}` : `${String(m)}:${pad(s)}`;
}

const dateFormat = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short" });
const dateTimeFormat = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

export function formatDate(iso: string, { withTime = false } = {}): string {
  return (withTime ? dateTimeFormat : dateFormat).format(new Date(iso));
}

const dayMonthFormat = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit" });

export function formatDayMonth(iso: string): string {
  return dayMonthFormat.format(new Date(iso));
}
