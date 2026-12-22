import { Link, useLocation } from "@tanstack/react-router";
import { SettingsIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Wordmark } from "@/components/brand/Wordmark";
import { buttonVariants } from "@/components/ui/button";
import { LanguageSwitcher } from "@/features/languages/LanguageSwitcher";
import { useIsDesktop } from "@/lib/useIsDesktop";
import { cn } from "@/lib/utils";

import { BottomNav } from "./BottomNav";
import { Sidebar } from "./Sidebar";

/** Navegação em volta do conteúdo: barra inferior no celular, menu lateral no desktop. */
export function NavFrame({ children }: { children: ReactNode }) {
  const isDesktop = useIsDesktop();
  const pathname = useLocation({ select: (location) => location.pathname });

  // Os irmãos condicionais não mudam a posição do conteúdo: redimensionar não o remonta.
  return (
    <div className="flex min-h-dvh">
      {isDesktop && <Sidebar />}
      <div className="min-w-0 flex-1">
        <main
          className={cn(
            "mx-auto max-w-260 pr-[max(1rem,env(safe-area-inset-right))] pl-[max(1rem,env(safe-area-inset-left))]",
            isDesktop
              ? "py-6"
              : "pt-[calc(1rem+env(safe-area-inset-top))] pb-[calc(72px+1.5rem+env(safe-area-inset-bottom))]",
          )}
        >
          {!isDesktop && pathname === "/" && (
            <header className="mb-3.5 flex items-center justify-between gap-2">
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
