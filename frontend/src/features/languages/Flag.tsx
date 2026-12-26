import { cn } from "@/lib/utils";

import { FLAGS, type Language } from "./languages";

export function Flag({ language, className }: { language: Language; className?: string }) {
  const Icon = FLAGS[language];
  return (
    <Icon
      aria-hidden="true"
      className={cn("ring-border h-4 w-6 shrink-0 rounded-[2px] ring-1", className)}
    />
  );
}
