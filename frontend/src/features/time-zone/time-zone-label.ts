/**
 * Texto de um nome de fuso do `Intl`. Sem um nome habitual ele vem como diferença para o
 * horário universal ("GMT-04:00"), mostrada como "Horário UTC−4".
 */
export function formatZoneName(name: string): string {
  const offset = /^(?:GMT|UTC)(?:([+−-])(\d{1,2})(?::(\d{2}))?)?$/.exec(name);
  if (!offset) return name.replace(" Padrão", "");

  const [, sign, hours = "0", minutes = "00"] = offset;
  if (!sign || (Number(hours) === 0 && minutes === "00")) return "Horário UTC";
  const suffix = minutes === "00" ? "" : `:${minutes}`;
  return `Horário UTC${sign === "+" ? "+" : "−"}${String(Number(hours))}${suffix}`;
}

/** `null` para uma região que o navegador não conhece: a tela não mostra a linha. */
export function timeZoneLabel(zone: string, now = new Date()): string | null {
  try {
    const format = new Intl.DateTimeFormat("pt-BR", {
      timeZone: zone,
      timeZoneName: "longGeneric",
    });
    const name = format.formatToParts(now).find((part) => part.type === "timeZoneName")?.value;
    return name ? formatZoneName(name) : null;
  } catch (error) {
    if (error instanceof RangeError) return null;
    throw error;
  }
}
