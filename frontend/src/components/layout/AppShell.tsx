import { useLocation } from "@tanstack/react-router";
import type { ReactNode } from "react";

import { NavFrame } from "./NavFrame";

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = useLocation({ select: (location) => location.pathname });

  // Modo foco (RF-004): a revisão não tem navegação; os estados vazios dela usam o NavFrame.
  if (pathname === "/review") {
    return (
      <main className="mx-auto min-h-dvh max-w-2xl pt-[calc(1rem+env(safe-area-inset-top))] pr-[max(1rem,env(safe-area-inset-right))] pb-[calc(1rem+env(safe-area-inset-bottom))] pl-[max(1rem,env(safe-area-inset-left))]">
        {children}
      </main>
    );
  }
  return <NavFrame>{children}</NavFrame>;
}
