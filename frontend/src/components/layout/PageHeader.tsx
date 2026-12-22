import { Link, type LinkProps } from "@tanstack/react-router";
import { ChevronLeftIcon, XIcon } from "lucide-react";
import type { ReactNode } from "react";

import { buttonVariants } from "@/components/ui/button";
import { useIsDesktop } from "@/lib/useIsDesktop";
import { cn } from "@/lib/utils";

/** Título das telas internas; no desktop, só com voltar se a tela não estiver no menu. */
export function PageHeader({
  title,
  backTo,
  desktopBack = false,
  close = false,
  note,
  actions,
}: {
  title: string;
  backTo: LinkProps["to"];
  desktopBack?: boolean;
  /** Voltar desenhado como "Fechar", nas telas de entrada de dados. */
  close?: boolean;
  /** Texto curto na linha do título. */
  note?: ReactNode;
  actions?: ReactNode;
}) {
  const isDesktop = useIsDesktop();
  return (
    <div className="flex min-h-11 items-center gap-1">
      {(desktopBack || !isDesktop) && (
        <Link
          to={backTo}
          aria-label={close ? "Fechar" : "Voltar"}
          className={buttonVariants({ variant: "ghost", size: "icon", className: "-ml-3" })}
        >
          {close ? <XIcon className="size-6" /> : <ChevronLeftIcon className="size-6" />}
        </Link>
      )}
      <h1
        className={cn(
          "font-heading min-w-0 text-[1.375rem] font-bold lg:text-[1.75rem]",
          !note && "flex-1",
          close && "text-xl",
        )}
      >
        {title}
      </h1>
      {note && <p className="text-muted-foreground mt-1.5 ml-3 flex-1 text-sm">{note}</p>}
      {actions}
    </div>
  );
}
