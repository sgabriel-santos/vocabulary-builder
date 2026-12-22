import type { QueryClient } from "@tanstack/react-query";
import { createRootRouteWithContext, Outlet } from "@tanstack/react-router";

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
  // No celular, os avisos sobem acima da barra de navegação (72 px).
  const bottom = useIsDesktop() ? "24px" : "88px";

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
