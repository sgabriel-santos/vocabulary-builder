import type { QueryClient } from "@tanstack/react-query";
import { createRootRouteWithContext, Outlet } from "@tanstack/react-router";

import { PwaUpdatePrompt } from "@/components/PwaUpdatePrompt";
import { Toaster } from "@/components/ui/sonner";

export interface RouterContext {
  queryClient: QueryClient;
}

export const Route = createRootRouteWithContext<RouterContext>()({
  component: RootLayout,
});

function RootLayout() {
  return (
    <>
      <Outlet />
      <Toaster
        offset={{
          top: "calc(24px + env(safe-area-inset-top))",
          bottom: "calc(24px + env(safe-area-inset-bottom))",
        }}
        mobileOffset={{
          top: "calc(16px + env(safe-area-inset-top))",
          bottom: "calc(16px + env(safe-area-inset-bottom))",
        }}
      />
      <PwaUpdatePrompt />
    </>
  );
}
