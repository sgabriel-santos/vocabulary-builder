import type { ReactNode } from "react";

import { useKeyboardInset } from "@/lib/useKeyboardInset";

/** Faixa inferior única da revisão (RF-011): a altura não muda entre as fases. */
export function ActionBand({ children }: { children?: ReactNode }) {
  const keyboard = useKeyboardInset();

  return (
    <div
      role="group"
      aria-label="Ações do cartão"
      style={keyboard > 0 ? { bottom: keyboard } : undefined}
      className="bg-card fixed inset-x-0 bottom-0 z-10 border-t pt-3.5 pr-[max(1rem,env(safe-area-inset-right))] pb-[calc(1.125rem+env(safe-area-inset-bottom))] pl-[max(1rem,env(safe-area-inset-left))] lg:px-5 lg:pt-4.5 lg:pb-5.5"
    >
      <div className="mx-auto flex h-14 max-w-170 gap-2 lg:h-15 lg:gap-3">{children}</div>
    </div>
  );
}
