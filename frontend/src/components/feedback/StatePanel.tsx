import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

interface StatePanelProps {
  art: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  role?: "alert";
  /** Abaixo de busca e filtros: mais baixo, para caber na tela junto com eles. */
  inline?: boolean;
}

/** Estado que ocupa a tela: solto no celular, dentro de um cartão no desktop. */
export function StatePanel({
  art,
  title,
  description,
  actions,
  role,
  inline = false,
}: StatePanelProps) {
  return (
    <section
      role={role}
      className={cn(
        "lg:bg-card flex flex-col items-center justify-center gap-3 px-2 text-center lg:rounded-xl lg:border lg:px-6 lg:py-10",
        inline
          ? "min-h-[min(29rem,calc(100dvh-20rem))] lg:min-h-[max(24rem,calc(100dvh-10rem))]"
          : "min-h-[min(35rem,calc(100dvh-12rem))] lg:min-h-[max(26.25rem,calc(100dvh-7rem))]",
      )}
    >
      {art}
      <h2 className="font-heading mt-1 text-[1.375rem] leading-tight font-bold lg:text-2xl">
        {title}
      </h2>
      {description && (
        <p className="text-muted-foreground max-w-105 leading-[1.55] text-pretty">{description}</p>
      )}
      {actions && (
        <div className="mt-3 flex w-full flex-col gap-2.5 sm:w-auto sm:flex-row">{actions}</div>
      )}
    </section>
  );
}
