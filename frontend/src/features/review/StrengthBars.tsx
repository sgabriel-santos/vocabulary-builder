import { cn } from "@/lib/utils";

const LEVEL_COLORS = [
  "bg-muted-foreground/30",
  "bg-red-500",
  "bg-orange-500",
  "bg-yellow-500",
  "bg-lime-500",
  "bg-green-600",
] as const;

/** Força da memória em 5 posições (RN-014); o `aria-label` garante que não dependa só da cor. */
export function StrengthBars({ strength }: { strength: number }) {
  const color = LEVEL_COLORS[strength] ?? LEVEL_COLORS[0];
  return (
    <span
      role="img"
      aria-label={`Força ${String(strength)} de 5`}
      className="inline-flex items-end gap-0.5"
    >
      {[1, 2, 3, 4, 5].map((position) => (
        <span
          key={position}
          data-filled={position <= strength}
          className={cn(
            "h-3 w-1.5 rounded-sm",
            position <= strength ? color : "bg-muted-foreground/20",
          )}
        />
      ))}
    </span>
  );
}
