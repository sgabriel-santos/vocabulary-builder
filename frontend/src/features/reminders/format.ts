export const ACTIVATION_ERROR = "Não foi possível ativar os lembretes. Tente novamente.";

/** "19:00" -> "19h"; "19:30" -> "19h30". */
export function formatHour(time: string): string {
  const [hour = "", minute = ""] = time.split(":");
  return `${String(Number(hour))}h${minute === "00" ? "" : minute}`;
}

/** A partir das 20h o lembrete e o da ofensiva viram um aviso só (RN-006). */
export const hasStreakNotice = (time: string) => time < "20:00";
