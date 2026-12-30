import { type ReactNode, useLayoutEffect, useRef } from "react";

import { useKeyboardInset } from "@/lib/useKeyboardInset";
import { cn } from "@/lib/utils";

/** Altura ocupada pela faixa com aviso; o `FocusFrame` a usa como folga do conteúdo. */
const HEIGHT_VAR = "--action-band-height";

interface ActionBandProps {
  /** Falha de conexão, acima das ações. */
  notice?: ReactNode;
  /** No desktop, as ações ficam ao lado do aviso, e não abaixo. */
  beside?: boolean;
  /** Classes da linha das ações. */
  className?: string;
  children?: ReactNode;
}

/** Faixa inferior única da revisão (RF-011): a altura só muda com o aviso de falha. */
export function ActionBand({ notice, beside = false, className, children }: ActionBandProps) {
  const keyboard = useKeyboardInset();
  const band = useRef<HTMLDivElement>(null);
  const hasNotice = Boolean(notice);

  useLayoutEffect(() => {
    const element = band.current;
    if (!hasNotice || !element) return;
    const root = document.documentElement;
    const measure = () => {
      root.style.setProperty(HEIGHT_VAR, `${String(element.offsetHeight + keyboard)}px`);
    };
    measure();
    // Com o teclado aberto, a faixa maior poderia cobrir o campo em que se escreve.
    const field = document.activeElement;
    if (field instanceof HTMLInputElement) {
      const covered = field.getBoundingClientRect().bottom - element.getBoundingClientRect().top;
      if (covered > 0) window.scrollBy(0, covered + 12);
    }
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
    observer?.observe(element);
    return () => {
      observer?.disconnect();
      root.style.removeProperty(HEIGHT_VAR);
    };
  }, [hasNotice, keyboard]);

  return (
    <div
      ref={band}
      role="group"
      aria-label="Ações do cartão"
      style={keyboard > 0 ? { bottom: keyboard } : undefined}
      className="bg-card fixed inset-x-0 bottom-0 z-10 border-t pt-3.5 pr-[max(1rem,env(safe-area-inset-right))] pb-[calc(1.125rem+env(safe-area-inset-bottom))] pl-[max(1rem,env(safe-area-inset-left))] lg:px-5 lg:pt-4.5 lg:pb-5.5"
    >
      <div
        className={cn(
          "mx-auto flex max-w-170 flex-col gap-3.5",
          beside ? "lg:flex-row lg:items-center lg:gap-6" : "lg:gap-5.5",
        )}
      >
        {notice}
        <div className={cn("flex h-14 gap-2 lg:h-15 lg:gap-3", className)}>{children}</div>
      </div>
    </div>
  );
}
