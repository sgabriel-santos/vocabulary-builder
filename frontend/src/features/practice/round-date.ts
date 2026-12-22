const timeFormat = new Intl.DateTimeFormat("pt-BR", { hour: "2-digit", minute: "2-digit" });
const dayMonthFormat = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit" });
const dateFormat = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short" });

export function formatTime(iso: string): string {
  return timeFormat.format(new Date(iso));
}

/** "Hoje, 10:42", "Ontem, 21:15", "20/12, 08:30"; o ano só aparece se não for o atual. */
export function formatRoundDate(iso: string, now = new Date()): string {
  const date = new Date(iso);
  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
  let day: string;
  if (date.toDateString() === now.toDateString()) day = "Hoje";
  else if (date.toDateString() === yesterday.toDateString()) day = "Ontem";
  else if (date.getFullYear() === now.getFullYear()) day = dayMonthFormat.format(date);
  else day = dateFormat.format(date);
  return `${day}, ${formatTime(iso)}`;
}
