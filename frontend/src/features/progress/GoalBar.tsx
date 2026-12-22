import { cn } from "@/lib/utils";

/** Meta do dia (RN-005). Sem cartões no dia, não há barra (FRD §6.2). */
export function GoalBar({
  done,
  total,
  compact = false,
  large = false,
}: {
  done: number;
  total: number;
  compact?: boolean;
  /** Cartão do Início no desktop: o número em destaque. */
  large?: boolean;
}) {
  if (total === 0) return null;
  const complete = !compact && done >= total;
  const count = `${String(done)} de ${String(total)}`;
  const cards = total === 1 ? "cartão" : "cartões";
  return (
    <div className={cn("flex flex-col", large ? "gap-5" : compact ? "gap-1" : "gap-1.5")}>
      {large ? (
        <div className="flex flex-col gap-1">
          <span className="text-[0.9375rem] font-bold">Meta de hoje</span>
          <span className="text-muted-foreground">
            <span className="font-heading text-foreground text-[2.5rem] leading-tight font-bold">
              {done}
            </span>{" "}
            de {total} {cards}
          </span>
        </div>
      ) : (
        <div className={cn("flex justify-between gap-2", compact ? "text-[0.8125rem]" : "text-sm")}>
          <span className="font-bold">Meta de hoje</span>
          <span className="text-muted-foreground">{compact ? count : `${count} ${cards}`}</span>
        </div>
      )}
      <div
        role="progressbar"
        aria-label="Meta de hoje"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={done}
        aria-valuetext={`${count} ${cards}`}
        className={cn(
          "bg-muted overflow-hidden rounded-full",
          compact ? "h-2" : large ? "h-3" : "h-2.5",
        )}
      >
        <div
          className={cn("h-full rounded-full", complete ? "bg-success" : "bg-primary")}
          style={{ width: `${String(Math.min(100, (done / total) * 100))}%` }}
        />
      </div>
    </div>
  );
}
