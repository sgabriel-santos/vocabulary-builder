import { Link, type LinkProps } from "@tanstack/react-router";
import { ChevronLeftIcon } from "lucide-react";
import type { ReactNode } from "react";

import { buttonVariants } from "@/components/ui/button";
import { useIsDesktop } from "@/lib/useIsDesktop";

/** Título das telas internas; no celular, com voltar (o desktop tem o menu à vista). */
export function PageHeader({
  title,
  backTo,
  actions,
}: {
  title: string;
  backTo: LinkProps["to"];
  actions?: ReactNode;
}) {
  const isDesktop = useIsDesktop();
  return (
    <div className="flex min-h-11 items-center gap-2">
      {!isDesktop && (
        <Link
          to={backTo}
          aria-label="Voltar"
          className={buttonVariants({ variant: "ghost", size: "icon" })}
        >
          <ChevronLeftIcon className="size-5.5" />
        </Link>
      )}
      <h1 className="font-heading min-w-0 flex-1 text-2xl font-bold">{title}</h1>
      {actions}
    </div>
  );
}
