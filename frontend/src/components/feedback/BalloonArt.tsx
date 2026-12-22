import type { LucideIcon } from "lucide-react";

import { cn } from "@/lib/utils";

/** Os dois balões do logo, com um ícone em cada um. */
export function BalloonArt({
  icon: Icon,
  badge: Badge,
  muted = false,
}: {
  icon: LucideIcon;
  badge: LucideIcon;
  muted?: boolean;
}) {
  return (
    <svg viewBox="0 0 64 64" aria-hidden="true" className="size-33 shrink-0">
      <path
        d="M7 14a6 6 0 0 1 6-6h20a6 6 0 0 1 6 6v14a6 6 0 0 1-6 6H20l-7 6v-6.3A6 6 0 0 1 7 28z"
        className={muted ? "fill-muted" : "fill-secondary"}
      />
      <Icon
        x={14}
        y={12}
        width={18}
        height={18}
        strokeWidth={2.4}
        className={cn(muted ? "text-muted-foreground" : "text-primary")}
      />
      <path
        d="M58 32a6 6 0 0 0-6-6H31a6 6 0 0 0-6 6v14a6 6 0 0 0 6 6h13l7 6v-6.3a6 6 0 0 0 7-5.7z"
        className="fill-coral stroke-card"
        strokeWidth={2.5}
      />
      <Badge x={32.5} y={30} width={18} height={18} strokeWidth={3} className="text-card" />
    </svg>
  );
}
