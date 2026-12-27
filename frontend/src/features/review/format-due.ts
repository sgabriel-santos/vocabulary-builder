/** Próxima revisão no detalhe (§2.7); dias de calendário no fuso da conta, calculados pelo servidor. */
export function formatDue(dueInDays: number | null, suspended: boolean): string {
  if (suspended) return "Suspenso";
  if (dueInDays === null) return "Ainda não revisado";
  if (dueInDays === 0) return "hoje";
  if (dueInDays === 1) return "amanhã";
  if (dueInDays > 1) return `em ${String(dueInDays)} dias`;
  const late = -dueInDays;
  return late === 1 ? "atrasado há 1 dia" : `atrasado há ${String(late)} dias`;
}
