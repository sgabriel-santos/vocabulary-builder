import { Link, useLocation } from "@tanstack/react-router";
import { SettingsIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Wordmark } from "@/components/brand/Wordmark";
import { buttonVariants } from "@/components/ui/button";
import { LanguageSwitcher } from "@/features/languages/LanguageSwitcher";
import { useIsDesktop, useIsWide } from "@/lib/useIsDesktop";
import { cn } from "@/lib/utils";

import { BottomNav } from "./BottomNav";
import { Sidebar } from "./Sidebar";

/** Navegação em volta do conteúdo: barra inferior no celular, menu lateral no desktop. */
export function NavFrame({ children }: { children: ReactNode }) {
  const isDesktop = useIsDesktop();
  const pathname = useLocation({ select: (location) => location.pathname });
  // No desktop largo, o painel do termo vai até a borda: a própria lista cuida do espaçamento.
  const fullBleed = useIsWide() && pathname === "/terms";

  // Os irmãos condicionais não mudam a posição do conteúdo: redimensionar não o remonta.
  return (
    <div className="flex min-h-dvh">
      {isDesktop && <Sidebar />}
      <div className="min-w-0 flex-1">
        <main
          className={cn(
            !fullBleed && "mx-auto",
            fullBleed
              ? undefined
              : isDesktop
                ? "max-w-274 px-7 py-6"
                : "max-w-260 pt-[calc(0.625rem+env(safe-area-inset-top))] pr-[max(1rem,env(safe-area-inset-right))] pb-[calc(72px+1.5rem+env(safe-area-inset-bottom))] pl-[max(1rem,env(safe-area-inset-left))]",
          )}
        >
          {!isDesktop && pathname === "/" && (
            <header className="mb-3 flex items-center justify-between gap-2">
              <Wordmark />
              <div className="flex items-center gap-1">
                <LanguageSwitcher />
                <Link
                  to="/settings"
                  aria-label="Configurações"
                  title="Configurações"
                  className={buttonVariants({ variant: "ghost", size: "icon" })}
                >
                  <SettingsIcon className="text-muted-foreground size-5.5" />
                </Link>
              </div>
            </header>
          )}
          {children}
        </main>
      </div>
      {!isDesktop && <BottomNav />}
    </div>
  );
}
