import { LoaderCircleIcon } from "lucide-react";

/** "Reprocessando…" quando o enriquecimento anterior continua visível abaixo (FRD §6). */
export function ProcessingNotice({ hasPrevious }: { hasPrevious: boolean }) {
  return (
    <p role="status" className="text-muted-foreground flex items-center gap-2 text-sm">
      <LoaderCircleIcon className="size-4 animate-spin" aria-hidden />
      {hasPrevious ? "Reprocessando…" : "Processando…"}
    </p>
  );
}
