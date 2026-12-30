import { Link } from "@tanstack/react-router";
import { XIcon } from "lucide-react";
import type { ReactNode } from "react";

import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export type FocusProgress =
  { kind: "goal"; done: number; total: number } | { kind: "extras"; remaining: number };

function Progress({ progress }: { progress: FocusProgress }) {
  if (progress.kind === "extras") {
    const { remaining } = progress;
    return (
      <p className="text-muted-foreground text-center text-sm font-bold">
        {remaining === 0
          ? "Extras"
          : `Extras · ${String(remaining)} ${remaining === 1 ? "restante" : "restantes"}`}
      </p>
    );
  }
  const { done, total } = progress;
  if (total === 0) return null;
  return (
    <div className="flex items-center gap-2 lg:gap-3">
      <div
        role="progressbar"
        aria-label="Progresso da meta"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={done}
        aria-valuetext={`${String(done)} de ${String(total)} ${total === 1 ? "cartão" : "cartões"}`}
        className="bg-muted h-2.5 flex-1 overflow-hidden rounded-full lg:h-3"
      >
        <div
          className="bg-primary h-full rounded-full motion-safe:transition-[width] motion-safe:duration-200 motion-safe:ease-out"
          style={{ width: `${String(Math.min(100, (done / total) * 100))}%` }}
        />
      </div>
      <span
        aria-hidden="true"
        className="text-muted-foreground min-w-8.5 text-right text-[0.8125rem] font-bold lg:text-[0.9375rem]"
      >
        {done}/{total}
      </span>
    </div>
  );
}

/**
 * Modo foco (RF-004): só fechar, progresso, desfazer e o menu do cartão. No fim da sessão
 * (`finished`) sobra o desfazer: os botões do resumo já saem da tela.
 */
export function FocusFrame({
  progress,
  actions,
  finished = false,
  children,
}: {
  progress: FocusProgress | null;
  actions?: ReactNode;
  finished?: boolean;
  children: ReactNode;
}) {
  return (
    <div className="flex min-h-dvh flex-col">
      <header
        className={cn(
          "mx-auto flex w-full max-w-260 items-center gap-2 pt-[calc(0.625rem+env(safe-area-inset-top))] pr-[max(0.75rem,env(safe-area-inset-right))] pl-[max(0.75rem,env(safe-area-inset-left))] lg:gap-3 lg:px-5 lg:pt-5",
          finished && "min-h-13.5 justify-end",
        )}
      >
        {!finished && (
          <>
            <Link
              to="/"
              aria-label="Encerrar revisão"
              title="Encerrar revisão"
              className={buttonVariants({ variant: "ghost", size: "icon" })}
            >
              <XIcon aria-hidden="true" className="text-muted-foreground size-6" />
            </Link>
            <div className="min-w-0 flex-1">{progress && <Progress progress={progress} />}</div>
          </>
        )}
        {actions}
      </header>
      {/* A folga embaixo deixa o fim do conteúdo acima da faixa de ações, que cresce com um aviso. */}
      <main className="mx-auto flex w-full max-w-180 flex-1 flex-col pt-4 pr-[max(1rem,env(safe-area-inset-right))] pb-[max(calc(7rem+env(safe-area-inset-bottom)),calc(var(--action-band-height,0px)+1.5rem))] pl-[max(1rem,env(safe-area-inset-left))] lg:justify-center lg:px-5">
        {children}
      </main>
    </div>
  );
}
