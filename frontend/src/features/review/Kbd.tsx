import { useIsDesktop } from "@/lib/useIsDesktop";

/** Atalho visível no desktop (RF-012); fora do nome acessível do botão. */
export function Kbd({ children }: { children: string }) {
  if (!useIsDesktop()) return null;
  return (
    <kbd
      aria-hidden="true"
      className="rounded-md border border-current/40 px-1.5 py-0.5 font-sans text-xs leading-none font-bold"
    >
      {children}
    </kbd>
  );
}
