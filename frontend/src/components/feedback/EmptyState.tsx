import { Plus, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { BalloonArt } from "./BalloonArt";
import { StatePanel } from "./StatePanel";

interface EmptyStateProps {
  icon: LucideIcon;
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  badge?: LucideIcon;
  /** `success`: o vazio é uma conquista (dia em dia, limite atingido); `muted`: nada encontrado. */
  tone?: "default" | "success" | "muted";
  /** Ver `StatePanel`. */
  inline?: boolean;
}

export function EmptyState({ icon, badge = Plus, tone, inline, ...panel }: EmptyStateProps) {
  return (
    <StatePanel
      art={
        <BalloonArt
          icon={icon}
          badge={badge}
          tone={tone}
          className={inline ? "size-28 lg:size-36" : undefined}
        />
      }
      inline={inline}
      {...panel}
    />
  );
}
