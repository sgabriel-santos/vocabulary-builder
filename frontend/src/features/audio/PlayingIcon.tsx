import { Volume2Icon } from "lucide-react";

import { cn } from "@/lib/utils";

/** Alto-falante com as ondas acendendo em sequência; parado com "reduzir movimento". */
export function PlayingIcon({ className }: { className?: string }) {
  return (
    <Volume2Icon
      aria-hidden="true"
      data-testid="playing-icon"
      className={cn(
        "motion-safe:[&>path:nth-child(n+2)]:animate-audio-wave [&>path:nth-child(3)]:[animation-delay:225ms]",
        className,
      )}
    />
  );
}
