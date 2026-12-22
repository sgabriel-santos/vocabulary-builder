import { Link, type LinkProps } from "@tanstack/react-router";
import { HouseIcon, ListIcon, type LucideIcon, PencilIcon, PlusIcon, CopyIcon } from "lucide-react";

import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

function Item({
  to,
  label,
  icon: Icon,
  exact = false,
}: {
  to: LinkProps["to"];
  label: string;
  icon: LucideIcon;
  exact?: boolean;
}) {
  return (
    <Link
      to={to}
      activeOptions={{ exact, includeSearch: false }}
      className="text-muted-foreground aria-[current=page]:text-primary focus-visible:ring-ring flex min-h-11 min-w-14 flex-col items-center justify-center gap-0.5 rounded-lg text-xs font-medium outline-none focus-visible:ring-3 aria-[current=page]:font-bold"
    >
      <Icon aria-hidden="true" className="size-5.5" />
      <span>{label}</span>
    </Link>
  );
}

/** Barra inferior do celular (RF-002). */
export function BottomNav() {
  return (
    <nav
      aria-label="Navegação principal"
      className="bg-card fixed inset-x-0 bottom-0 z-10 flex h-[calc(72px+env(safe-area-inset-bottom))] items-center justify-around border-t px-1 pb-[env(safe-area-inset-bottom)]"
    >
      <Item to="/" label="Início" icon={HouseIcon} exact />
      <Item to="/review" label="Revisar" icon={CopyIcon} />
      <Link
        to="/capture"
        aria-label="Adicionar termo"
        activeOptions={{ includeSearch: false }}
        className={cn(buttonVariants(), "size-13 rounded-2xl")}
      >
        <PlusIcon aria-hidden="true" className="size-6.5" />
      </Link>
      <Item to="/practice" label="Praticar" icon={PencilIcon} />
      <Item to="/terms" label="Termos" icon={ListIcon} />
    </nav>
  );
}
