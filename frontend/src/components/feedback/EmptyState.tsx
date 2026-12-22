import { Plus, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { BalloonArt } from "./BalloonArt";

interface EmptyStateProps {
  icon: LucideIcon;
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  badge?: LucideIcon;
}

export function EmptyState({ icon, title, description, actions, badge = Plus }: EmptyStateProps) {
  return (
    <section className="flex flex-col items-center gap-3 px-2 py-10 text-center">
      <BalloonArt icon={icon} badge={badge} />
      <h2 className="font-heading text-[1.375rem] leading-tight font-bold">{title}</h2>
      {description && (
        <p className="text-muted-foreground max-w-105 leading-relaxed text-pretty">{description}</p>
      )}
      {actions && (
        <div className="mt-3 flex w-full flex-col gap-2.5 sm:w-auto sm:flex-row">{actions}</div>
      )}
    </section>
  );
}
