import { Link, type LinkProps } from "@tanstack/react-router";
import { ChevronLeftIcon } from "lucide-react";
import type { ReactNode } from "react";

import { buttonVariants } from "@/components/ui/button";
import { useIsDesktop } from "@/lib/useIsDesktop";

/** Título das telas internas; no desktop, só com voltar se a tela não estiver no menu. */
export function PageHeader({
  title,
  backTo,
  desktopBack = false,
  actions,
}: {
  title: string;
  backTo: LinkProps["to"];
  desktopBack?: boolean;
  actions?: ReactNode;
}) {
  const isDesktop = useIsDesktop();
  return (
    <div className="flex min-h-11 items-center gap-1">
      {(desktopBack || !isDesktop) && (
        <Link
          to={backTo}
          aria-label="Voltar"
          className={buttonVariants({ variant: "ghost", size: "icon", className: "-ml-3" })}
        >
          <ChevronLeftIcon className="size-6" />
        </Link>
      )}
      <h1 className="font-heading min-w-0 flex-1 text-[1.375rem] font-bold lg:text-[1.75rem]">
        {title}
      </h1>
      {actions}
    </div>
  );
}
