import type { QueryClient } from "@tanstack/react-query";
import { createRootRouteWithContext, Outlet, useLocation } from "@tanstack/react-router";

import { PwaUpdatePrompt } from "@/components/PwaUpdatePrompt";
import { Toaster } from "@/components/ui/sonner";
import { useIsDesktop } from "@/lib/useIsDesktop";

export interface RouterContext {
  queryClient: QueryClient;
}

export const Route = createRootRouteWithContext<RouterContext>()({
  component: RootLayout,
});

function RootLayout() {
  const isDesktop = useIsDesktop();
  const isReview = useLocation({ select: ({ pathname }) => pathname === "/review" });
  // Acima da faixa de notas (até 93 px) ou, no celular, da barra de navegação (72 px).
  const bottom = isReview ? "108px" : isDesktop ? "24px" : "88px";

  return (
    <>
      <Outlet />
      <Toaster
        offset={{
          top: "calc(24px + env(safe-area-inset-top))",
          bottom: `calc(${bottom} + env(safe-area-inset-bottom))`,
        }}
        mobileOffset={{
          top: "calc(16px + env(safe-area-inset-top))",
          bottom: `calc(${bottom} + env(safe-area-inset-bottom))`,
        }}
      />
      <PwaUpdatePrompt />
    </>
  );
}
