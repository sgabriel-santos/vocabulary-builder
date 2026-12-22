import { useIsDesktop } from "@/lib/useIsDesktop";
import { cn } from "@/lib/utils";

/** Atalho visível no desktop (RF-012); fora do nome acessível do botão. */
export function Kbd({ children, className }: { children: string; className?: string }) {
  if (!useIsDesktop()) return null;
  return (
    <kbd
      aria-hidden="true"
      className={cn(
        "rounded-[6px] border border-current/55 px-1.75 py-1 font-sans text-xs leading-none font-bold",
        className,
      )}
    >
      {children}
    </kbd>
  );
}
