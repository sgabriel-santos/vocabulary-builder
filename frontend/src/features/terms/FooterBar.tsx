import type { ReactNode } from "react";

/** Ação principal das telas de entrada no celular, presa acima da barra de navegação. */
export function FooterBar({ children }: { children: ReactNode }) {
  return (
    <>
      <div aria-hidden="true" className="h-16" />
      <div className="bg-card fixed inset-x-0 bottom-[calc(72px+env(safe-area-inset-bottom))] z-10 border-t pt-3.5 pr-[max(1rem,env(safe-area-inset-right))] pb-4.5 pl-[max(1rem,env(safe-area-inset-left))]">
        {children}
      </div>
    </>
  );
}
