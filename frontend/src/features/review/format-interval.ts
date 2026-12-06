const MINUTE = 60;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

const decimal = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });

/** Intervalo até o próximo vencimento no formato da RN-017 ("10 min", "4 d", "1,5 a"). */
export function formatInterval(seconds: number): string {
  if (seconds < HOUR) return `${String(Math.max(1, Math.round(seconds / MINUTE)))} min`;
  if (seconds < DAY) return `${String(Math.min(23, Math.round(seconds / HOUR)))} h`;
  const days = seconds / DAY;
  if (days < 31) return `${String(Math.min(30, Math.round(days)))} d`;
  const months = days / 30;
  if (months < 12) return `${String(Math.min(11, Math.round(months)))} m`;
  return `${decimal.format(Math.round((days / 365) * 10) / 10)} a`;
}
