import type { LucideIcon } from "lucide-react";

import { cn } from "@/lib/utils";

const TONES = {
  default: { back: "fill-secondary", icon: "text-primary", front: "fill-coral" },
  success: { back: "fill-success-soft", icon: "text-success-text", front: "fill-primary" },
  muted: { back: "fill-muted", icon: "text-muted-foreground", front: "fill-coral" },
};

/** Os dois balões do logo, com um ícone em cada um. */
export function BalloonArt({
  icon: Icon,
  badge: Badge,
  tone = "default",
  outline = "stroke-card",
  className,
}: {
  icon: LucideIcon;
  badge: LucideIcon;
  tone?: keyof typeof TONES;
  /** Cor do fundo em que o desenho está: separa os balões sem aparecer em volta. */
  outline?: "stroke-card" | "stroke-background";
  className?: string;
}) {
  const { back, icon, front } = TONES[tone];
  return (
    <svg
      viewBox="0 0 64 64"
      aria-hidden="true"
      className={cn("size-33 shrink-0 lg:size-42", className)}
    >
      <path
        d="M7 14a6 6 0 0 1 6-6h20a6 6 0 0 1 6 6v14a6 6 0 0 1-6 6H20l-7 6v-6.3A6 6 0 0 1 7 28z"
        className={back}
      />
      <Icon x={14} y={12} width={18} height={18} strokeWidth={2.4} className={icon} />
      <path
        d="M58 32a6 6 0 0 0-6-6H31a6 6 0 0 0-6 6v14a6 6 0 0 0 6 6h13l7 6v-6.3a6 6 0 0 0 7-5.7z"
        className={cn(outline, front)}
        strokeWidth={2.5}
      />
      <Badge x={32.5} y={30} width={18} height={18} strokeWidth={3} className="text-card" />
    </svg>
  );
}
