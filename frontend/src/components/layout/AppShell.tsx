import { useQuery } from "@tanstack/react-query";
import { Link, useLocation } from "@tanstack/react-router";
import { PlusIcon, SettingsIcon } from "lucide-react";
import type { ReactNode } from "react";

import { meQueryOptions } from "@/api/client";
import { Button, buttonVariants } from "@/components/ui/button";
import { useLogout } from "@/features/auth/useLogout";
import { LanguageSwitcher } from "@/features/languages/LanguageSwitcher";
import { reviewSessionQueryOptions } from "@/features/review/session-query";
import { cn } from "@/lib/utils";

const navLinkClass = "text-muted-foreground hover:text-foreground text-sm";

export function AppShell({ children }: { children: ReactNode }) {
  const me = useQuery(meQueryOptions());
  const logout = useLogout();
  const pathname = useLocation({ select: (location) => location.pathname });
  const reviewTotal = useQuery(reviewSessionQueryOptions()).data?.summary.total;

  return (
    <div className="min-h-dvh">
      {/* viewport-fit=cover: no app instalado o Android desenha a página por trás das barras do sistema */}
      {/* Celular: marca e ações na 1ª linha, navegação na 2ª, para o nome não ser cortado (RF-020) */}
      <header className="bg-background sticky top-0 z-10 flex flex-wrap items-center gap-x-4 gap-y-2 border-b pt-[calc(0.75rem+env(safe-area-inset-top))] pr-[max(1rem,env(safe-area-inset-right))] pb-3 pl-[max(1rem,env(safe-area-inset-left))]">
        <span className="font-semibold whitespace-nowrap">Vocabulary Builder</span>
        <LanguageSwitcher />
        <nav className="order-last flex w-full items-center gap-4 sm:order-none sm:w-auto sm:flex-1">
          <Link
            to="/"
            className={navLinkClass}
            activeProps={{ className: "text-foreground font-medium" }}
            activeOptions={{ exact: true, includeSearch: false }}
          >
            {reviewTotal === undefined ? "Revisar" : `Revisar · ${String(reviewTotal)}`}
          </Link>
          <Link
            to="/practice"
            className={navLinkClass}
            activeProps={{ className: "text-foreground font-medium" }}
            activeOptions={{ includeSearch: false }}
          >
            Praticar
          </Link>
          <Link
            to="/terms"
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
        <div className="ml-auto flex shrink-0 items-center gap-1 sm:ml-0 sm:gap-2">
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
      {/* Na sessão, o botão ficaria por cima dos botões de nota */}
      {pathname !== "/capture" && pathname !== "/review" && (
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
