import { Link, type LinkProps, useLocation } from "@tanstack/react-router";
import { HouseIcon, ListIcon, type LucideIcon, PlusIcon } from "lucide-react";

import { CardsIcon, PencilIcon } from "@/components/icons";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

function Item({
  to,
  label,
  icon: Icon,
  exact = false,
  current = false,
}: {
  to: LinkProps["to"];
  label: string;
  icon: LucideIcon;
  exact?: boolean;
  /** Marca o item também numa tela que não está sob a rota dele. */
  current?: boolean;
}) {
  return (
    <Link
      to={to}
      activeOptions={{ exact, includeSearch: false }}
      aria-current={current ? "page" : undefined}
      className="text-muted-foreground aria-[current=page]:text-primary focus-visible:ring-ring flex min-h-11 min-w-14 flex-col items-center justify-center gap-0.5 rounded-lg text-xs font-medium outline-none focus-visible:ring-3 aria-[current=page]:font-bold"
    >
      <Icon aria-hidden="true" className="size-5.5" />
      <span>{label}</span>
    </Link>
  );
}

/** Barra inferior do celular (RF-002). */
export function BottomNav() {
  const onStreak = useLocation({ select: ({ pathname }) => pathname === "/streak" });
  return (
    <nav
      aria-label="Navegação principal"
      className="bg-card fixed inset-x-0 bottom-0 z-10 flex h-[calc(72px+env(safe-area-inset-bottom))] items-center justify-around border-t px-1 pb-[env(safe-area-inset-bottom)]"
    >
      <Item to="/" label="Início" icon={HouseIcon} exact current={onStreak} />
      <Item to="/review" label="Revisar" icon={CardsIcon} />
      <Link
        to="/capture"
        aria-label="Adicionar termo"
        activeOptions={{ includeSearch: false }}
        className={cn(buttonVariants(), "size-13 rounded-[1rem]")}
      >
        <PlusIcon aria-hidden="true" className="size-6.5" strokeWidth={2.5} />
      </Link>
      <Item to="/practice" label="Praticar" icon={PencilIcon} />
      <Item to="/terms" label="Termos" icon={ListIcon} />
    </nav>
  );
}
