import { LoaderCircleIcon } from "lucide-react";

import { useDelayed } from "@/lib/useDelayed";
import { cn } from "@/lib/utils";

export const SPINNER_AFTER_MS = 300;

export function WaitSpinner({ className }: { className?: string }) {
  return (
    <LoaderCircleIcon
      aria-hidden="true"
      data-testid="wait-spinner"
      className={cn("size-5 shrink-0 motion-safe:animate-spin", className)}
      strokeWidth={3}
    />
  );
}

/** Montado só durante a espera: o atraso começa junto com ela. */
export function DelayedSpinner() {
  return useDelayed(true, SPINNER_AFTER_MS) ? <WaitSpinner /> : null;
}
