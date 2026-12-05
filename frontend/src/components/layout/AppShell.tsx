import { useQuery } from "@tanstack/react-query";
import { Link, useLocation } from "@tanstack/react-router";
import { PlusIcon, SettingsIcon } from "lucide-react";
import type { ReactNode } from "react";

import { meQueryOptions } from "@/api/client";
import { Button, buttonVariants } from "@/components/ui/button";
import { useLogout } from "@/features/auth/useLogout";
import { cn } from "@/lib/utils";

const navLinkClass = "text-muted-foreground hover:text-foreground text-sm";

export function AppShell({ children }: { children: ReactNode }) {
  const me = useQuery(meQueryOptions());
  const logout = useLogout();
  const pathname = useLocation({ select: (location) => location.pathname });

  return (
    <div className="min-h-dvh">
      {/* viewport-fit=cover: no app instalado o Android desenha a página por trás das barras do sistema */}
      <header className="bg-background sticky top-0 z-10 flex items-center justify-between gap-2 border-b pt-[calc(0.75rem+env(safe-area-inset-top))] pr-[max(1rem,env(safe-area-inset-right))] pb-3 pl-[max(1rem,env(safe-area-inset-left))]">
        <nav className="flex min-w-0 items-center gap-3 sm:gap-4">
          <span className="truncate font-semibold">Vocabulary Builder</span>
          <Link
            to="/"
            className={navLinkClass}
            activeProps={{ className: "text-foreground font-medium" }}
            activeOptions={{ exact: true, includeSearch: false }}
          >
            Termos
          </Link>
          <Link
            to="/import"
            className={navLinkClass}
            activeProps={{ className: "text-foreground font-medium" }}
          >
            Importar
          </Link>
        </nav>
        <div className="flex shrink-0 items-center gap-1 sm:gap-2">
          <span className="text-muted-foreground hidden truncate text-sm sm:inline">
            {me.data?.email}
          </span>
          <Link
            to="/settings"
            aria-label="Configurações"
            title="Configurações"
            className={buttonVariants({ variant: "ghost", size: "icon-sm" })}
            activeProps={{ className: "bg-muted" }}
          >
            <SettingsIcon />
          </Link>
          <Button
            variant="outline"
            size="sm"
            disabled={logout.isPending}
            onClick={() => {
              logout.mutate({});
            }}
          >
            Sair
          </Button>
        </div>
      </header>
      <main className="mx-auto max-w-2xl p-4 pb-[calc(6rem+env(safe-area-inset-bottom))]">
        {children}
      </main>
      {pathname !== "/capture" && (
        <Link
          to="/capture"
          aria-label="Capturar termo"
          className={cn(
            buttonVariants({ size: "icon-lg" }),
            "fixed right-[calc(1rem+env(safe-area-inset-right))] bottom-[calc(1rem+env(safe-area-inset-bottom))] size-14 rounded-full shadow-lg",
          )}
        >
          <PlusIcon className="size-6" />
        </Link>
      )}
    </div>
  );
}
