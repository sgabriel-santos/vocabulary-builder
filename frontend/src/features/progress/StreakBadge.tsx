import type { components } from "@/api/schema";
import { FlameIcon } from "@/components/icons";
import { cn } from "@/lib/utils";

type Situation = components["schemas"]["ProgressResponse"]["situation"];

/** A chama da ofensiva; apagada quando não há ofensiva em curso. */
export function StreakBadge({
  situation,
  className,
  iconClassName = "size-7.5",
}: {
  situation: Situation;
  className?: string;
  iconClassName?: string;
}) {
  const out = situation === "never" || situation === "broken";
  return (
    <span
      aria-hidden="true"
      className={cn(
        "flex shrink-0 items-center justify-center",
        out ? "bg-muted text-muted-foreground" : "bg-streak-soft text-streak",
        className,
      )}
    >
      <FlameIcon className={iconClassName} strokeWidth={2.2} />
    </span>
  );
}
