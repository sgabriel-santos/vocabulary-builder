// Aritmética sobre strings `AAAA-MM`, sempre em UTC: o fuso do aparelho não muda o dia.
const monthName = new Intl.DateTimeFormat("pt-BR", { month: "long", timeZone: "UTC" });

function parts(month: string): [year: number, index: number] {
  return [Number(month.slice(0, 4)), Number(month.slice(5, 7)) - 1];
}

export function monthOf(date: string): string {
  return date.slice(0, 7);
}

export function addMonths(month: string, count: number): string {
  const [year, index] = parts(month);
  return monthOf(new Date(Date.UTC(year, index + count, 1)).toISOString());
}

/** Os dias do mês como `AAAA-MM-DD`. */
export function monthDays(month: string): string[] {
  const [year, index] = parts(month);
  const length = new Date(Date.UTC(year, index + 1, 0)).getUTCDate();
  return Array.from({ length }, (_, day) => `${month}-${String(day + 1).padStart(2, "0")}`);
}

/** Coluna do dia numa semana que começa na segunda (0 a 6). */
export function weekColumn(date: string): number {
  return (new Date(`${date}T00:00:00Z`).getUTCDay() + 6) % 7;
}

/** "dezembro" */
export function longMonth(month: string): string {
  return monthName.format(new Date(`${month}-01T00:00:00Z`));
}

/** "Dezembro 2026" */
export function monthTitle(month: string): string {
  const name = longMonth(month);
  return `${name.charAt(0).toUpperCase()}${name.slice(1)} ${month.slice(0, 4)}`;
}
