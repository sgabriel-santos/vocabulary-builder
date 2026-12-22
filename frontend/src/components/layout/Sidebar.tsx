import { useQuery } from "@tanstack/react-query";
import { Link, type LinkProps, useLocation } from "@tanstack/react-router";
import {
  HouseIcon,
  ListIcon,
  type LucideIcon,
  PlusIcon,
  SettingsIcon,
  UploadIcon,
} from "lucide-react";
import type { ReactNode } from "react";

import { Wordmark } from "@/components/brand/Wordmark";
import { CardsIcon, PencilIcon } from "@/components/icons";
import { buttonVariants } from "@/components/ui/button";
import { LanguageSwitcher } from "@/features/languages/LanguageSwitcher";
import { StreakMiniCard } from "@/features/progress/StreakMiniCard";
import { reviewSessionQueryOptions } from "@/features/review/session-query";
import { cn } from "@/lib/utils";

function Item({
  to,
  label,
  icon: Icon,
  exact = false,
  current = false,
  children,
}: {
  to: LinkProps["to"];
  label: string;
  icon: LucideIcon;
  exact?: boolean;
  /** Marca o item também numa tela que não está sob a rota dele. */
  current?: boolean;
  children?: ReactNode;
}) {
  return (
    <Link
      to={to}
      activeOptions={{ exact, includeSearch: false }}
      aria-current={current ? "page" : undefined}
      className="group/item hover:bg-muted aria-[current=page]:bg-secondary aria-[current=page]:text-primary focus-visible:ring-ring flex h-11 items-center gap-3 rounded-[0.75rem] px-3 text-[0.9375rem] font-medium outline-none focus-visible:ring-3 aria-[current=page]:font-bold"
    >
      <Icon
        aria-hidden="true"
        className="text-muted-foreground group-aria-[current=page]/item:text-primary size-5"
      />
      <span>{label}</span>
      {children}
    </Link>
  );
}

/** Menu lateral do desktop (RF-003). */
export function Sidebar() {
  const pathname = useLocation({ select: (location) => location.pathname });
  const remaining =
    useQuery({ ...reviewSessionQueryOptions(), retryOnMount: false }).data?.summary.goal
      .remaining ?? 0;

  return (
    <aside className="bg-card sticky top-0 flex h-dvh w-62 shrink-0 flex-col gap-1.5 overflow-y-auto border-r px-3.5 py-5">
      <Wordmark className="px-2 pb-3.5" />
      <Link
        to="/capture"
        activeOptions={{ includeSearch: false }}
        className={cn(buttonVariants(), "font-heading mb-3 h-11.5 shrink-0 gap-2 text-[0.9375rem]")}
      >
        <PlusIcon aria-hidden="true" className="size-5" strokeWidth={2.5} />
        Adicionar termo
      </Link>
      <nav aria-label="Navegação principal" className="flex flex-col gap-1">
        <Item to="/" label="Início" icon={HouseIcon} exact current={pathname === "/streak"} />
        <Item to="/review" label="Revisar" icon={CardsIcon}>
          {remaining > 0 && (
            <span className="bg-primary text-primary-foreground ml-auto rounded-full px-2 text-xs font-bold tabular-nums">
              <span aria-hidden="true">{remaining}</span>
              <span className="sr-only">
                , {remaining} {remaining === 1 ? "cartão restante" : "cartões restantes"}
              </span>
            </span>
          )}
        </Item>
        <Item to="/practice" label="Praticar" icon={PencilIcon} />
        <Item to="/terms" label="Termos" icon={ListIcon} />
        <Item to="/import" label="Importar" icon={UploadIcon} />
      </nav>
      <div className="mt-auto flex flex-col gap-3 pt-3">
        {pathname !== "/" && pathname !== "/streak" && <StreakMiniCard />}
        <div className="flex items-center justify-between gap-1.5 border-t px-2 pt-3">
          <LanguageSwitcher menuSide="top" />
          <Link
            to="/settings"
            aria-label="Configurações"
            title="Configurações"
            activeOptions={{ includeSearch: false }}
            className={cn(
              buttonVariants({ variant: "ghost", size: "icon" }),
              "aria-[current=page]:bg-secondary aria-[current=page]:text-primary",
            )}
          >
            <SettingsIcon className="text-muted-foreground size-5" />
          </Link>
        </div>
      </div>
    </aside>
  );
}
