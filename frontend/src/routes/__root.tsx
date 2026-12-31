import type { QueryClient } from "@tanstack/react-query";
import { createRootRouteWithContext, Outlet, useLocation } from "@tanstack/react-router";

import { OpeningError } from "@/components/feedback/OpeningScreen";
import { PwaUpdatePrompt } from "@/components/PwaUpdatePrompt";
import { Toaster } from "@/components/ui/sonner";
import { useIsDesktop } from "@/lib/useIsDesktop";

export interface RouterContext {
  queryClient: QueryClient;
}

export const Route = createRootRouteWithContext<RouterContext>()({
  component: RootLayout,
  errorComponent: OpeningError,
  codeSplitGroupings: [["component"]],
});

function RootLayout() {
  const isDesktop = useIsDesktop();
  const pathname = useLocation({ select: (location) => location.pathname });
  // Acima da faixa de notas (até 93 px, ou mais com um aviso de falha) ou, no celular, da barra de navegação (72 px) e, na
  // captura, também do botão fixo (85 px).
  const bottom =
    pathname === "/review"
      ? "max(108px, var(--action-band-height, 0px) + 1rem)"
      : isDesktop
        ? "24px"
        : pathname.startsWith("/capture")
          ? "170px"
          : "88px";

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
