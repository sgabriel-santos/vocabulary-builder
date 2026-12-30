import type { ReactNode } from "react";

import { Logo } from "@/components/brand/Logo";
import { cn } from "@/lib/utils";

interface AuthFrameProps {
  /** `steps`: no celular, a marca vira uma faixa e o painel ocupa o resto (cadastro). */
  variant?: "brand" | "steps";
  /** No desktop, conteúdo de até 460 px em vez de 380 px. */
  wide?: boolean;
  children: ReactNode;
}

export function AuthFrame({ variant = "brand", wide = false, children }: AuthFrameProps) {
  const steps = variant === "steps";
  return (
    <main className="bg-primary flex min-h-dvh flex-col lg:flex-row">
      <div
        className={cn(
          "text-primary-foreground flex items-center lg:flex-1 lg:flex-col lg:justify-center lg:gap-2 lg:px-5 lg:py-10",
          steps ? "gap-1.5 px-5 py-3.5" : "flex-1 flex-col justify-center gap-1 px-5 py-6",
        )}
      >
        <Logo decorative className={cn("lg:size-55", steps ? "size-12" : "size-33")} />
        <p
          className={cn(
            "font-heading leading-[1.1] font-bold tracking-[-0.03em] lg:text-7xl",
            steps ? "text-[1.625rem]" : "text-[2.75rem]",
          )}
        >
          nexo
        </p>
        <p className={cn("text-sm lg:text-lg", steps && "hidden lg:block")}>
          nexus · <span lang="ko">넥소</span>
        </p>
      </div>
      <div
        className={cn(
          "bg-card flex justify-center rounded-t-[1.75rem] px-5 pt-7 pb-[calc(2rem+env(safe-area-inset-bottom))] lg:flex-1 lg:items-center lg:rounded-none lg:py-10",
          steps && "flex-1 items-start",
        )}
      >
        {/* Do tamanho do painel, para a troca de passo não deslocar o conteúdo na vertical. */}
        <div
          className={cn(
            "flex w-full justify-center lg:items-center",
            steps && "self-stretch [view-transition-name:signup-step]",
          )}
        >
          <div className={cn("flex w-full flex-col gap-4.5", wide ? "max-w-115" : "max-w-95")}>
            {children}
          </div>
        </div>
      </div>
    </main>
  );
}
