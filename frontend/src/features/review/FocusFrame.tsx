import { Link } from "@tanstack/react-router";
import { XIcon } from "lucide-react";
import type { ReactNode } from "react";

import { buttonVariants } from "@/components/ui/button";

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
    <div className="flex items-center gap-2">
      <div
        role="progressbar"
        aria-label="Progresso da meta"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={done}
        aria-valuetext={`${String(done)} de ${String(total)} ${total === 1 ? "cartão" : "cartões"}`}
        className="bg-muted h-2.5 flex-1 overflow-hidden rounded-full"
      >
        <div
          className="bg-primary h-full rounded-full"
          style={{ width: `${String(Math.min(100, (done / total) * 100))}%` }}
        />
      </div>
      <span aria-hidden="true" className="text-muted-foreground text-[0.8125rem] font-bold">
        {done}/{total}
      </span>
    </div>
  );
}

/** Modo foco (RF-004): só fechar, progresso, desfazer e o menu do cartão. */
export function FocusFrame({
  progress,
  actions,
  children,
}: {
  progress: FocusProgress | null;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="mx-auto flex w-full max-w-260 items-center gap-2 pt-[calc(0.75rem+env(safe-area-inset-top))] pr-[max(0.75rem,env(safe-area-inset-right))] pl-[max(0.75rem,env(safe-area-inset-left))]">
        <Link
          to="/"
          aria-label="Encerrar revisão"
          title="Encerrar revisão"
          className={buttonVariants({ variant: "ghost", size: "icon" })}
        >
          <XIcon aria-hidden="true" className="size-5.5" />
        </Link>
        <div className="min-w-0 flex-1">{progress && <Progress progress={progress} />}</div>
        {actions}
      </header>
      {/* A folga embaixo deixa o fim do conteúdo acima da faixa de ações. */}
      <main className="mx-auto flex w-full max-w-180 flex-1 flex-col pt-5 pr-[max(1rem,env(safe-area-inset-right))] pb-[calc(7rem+env(safe-area-inset-bottom))] pl-[max(1rem,env(safe-area-inset-left))] lg:justify-center">
        {children}
      </main>
    </div>
  );
}
