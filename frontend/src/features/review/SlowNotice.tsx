import { useDelayed } from "@/lib/useDelayed";
import { cn } from "@/lib/utils";

import { SLOW_MESSAGE } from "./labels";

const SLOW_AFTER_MS = 4_000;

/** Montado só durante a conferência: a região já existe quando o texto chega ao leitor de tela. */
export function SlowNotice() {
  const slow = useDelayed(true, SLOW_AFTER_MS);
  return (
    <p
      role="status"
      className={cn(
        slow
          ? "text-muted-foreground mt-1 text-center text-sm leading-normal text-balance"
          : "sr-only",
      )}
    >
      {slow && SLOW_MESSAGE}
    </p>
  );
}
