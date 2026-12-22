import { CircleAlert, Info, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

const tones = {
  info: { box: "bg-secondary", icon: "text-primary", Icon: Info },
  warning: { box: "bg-warning-soft", icon: "text-warning-text", Icon: TriangleAlert },
  danger: { box: "bg-danger-soft", icon: "text-danger-text", Icon: CircleAlert },
};

interface NoticeProps {
  tone: keyof typeof tones;
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
}

export function Notice({ tone, title, description, action, className }: NoticeProps) {
  const { box, icon, Icon } = tones[tone];
  return (
    <div
      role={tone === "danger" ? "alert" : "status"}
      className={cn("flex flex-wrap items-start gap-2.5 rounded-lg px-3.5 py-3", box, className)}
    >
      <Icon aria-hidden="true" className={cn("size-5 shrink-0", icon)} />
      <div className="flex-[1_1_11rem] text-sm leading-normal">
        <p className="font-bold">{title}</p>
        {description && <p>{description}</p>}
      </div>
      {action}
    </div>
  );
}
