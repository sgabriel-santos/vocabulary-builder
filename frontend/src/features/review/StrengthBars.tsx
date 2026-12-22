import { cn } from "@/lib/utils";

const LEVEL_COLORS = [
  "bg-muted",
  "bg-danger",
  "bg-streak",
  "bg-[#E8A200]",
  "bg-success",
  "bg-success",
] as const;

/** Força da memória em 5 posições (RN-014); o `aria-label` garante que não dependa só da cor. */
export function StrengthBars({ strength }: { strength: number }) {
  const color = LEVEL_COLORS[strength] ?? LEVEL_COLORS[0];
  return (
    <span
      role="img"
      aria-label={`Força ${String(strength)} de 5`}
      className="inline-flex gap-[3px]"
    >
      {[1, 2, 3, 4, 5].map((position) => (
        <span
          key={position}
          data-filled={position <= strength}
          className={cn("h-3.5 w-1.5 rounded-[2px]", position <= strength ? color : "bg-muted")}
        />
      ))}
    </span>
  );
}
