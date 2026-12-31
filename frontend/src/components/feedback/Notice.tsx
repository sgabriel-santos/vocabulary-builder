import { Info, Search, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

const tones = {
  neutral: { box: "bg-muted", icon: "text-muted-foreground", Icon: Search },
  info: { box: "bg-secondary", icon: "text-primary", Icon: Info },
  warning: { box: "bg-warning-soft", icon: "text-warning-text", Icon: TriangleAlert },
  danger: { box: "bg-danger-soft", icon: "text-danger-text", Icon: TriangleAlert },
};

interface NoticeProps {
  tone: keyof typeof tones;
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
  /** `danger` é `alert` por padrão. */
  role?: "status" | "alert";
}

export function Notice({ tone, title, description, action, className, role }: NoticeProps) {
  const { box, icon, Icon } = tones[tone];
  return (
    <div
      role={role ?? (tone === "danger" ? "alert" : "status")}
      className={cn("flex flex-wrap items-start gap-2.5 rounded-lg px-3.5 py-3", box, className)}
    >
      <Icon aria-hidden="true" className={cn("size-5 shrink-0", icon)} />
      <div className="flex-[1_1_11rem] text-sm leading-[1.45]">
        <p className="font-bold">{title}</p>
        {description && <p>{description}</p>}
      </div>
      {action}
    </div>
  );
}
