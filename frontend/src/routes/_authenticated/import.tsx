import { createFileRoute, redirect } from "@tanstack/react-router";

import { ImportScreen } from "@/features/terms/ImportScreen";
import { isDesktopViewport } from "@/lib/useIsDesktop";

export const Route = createFileRoute("/_authenticated/import")({
  beforeLoad: () => {
    if (!isDesktopViewport()) {
      // eslint-disable-next-line @typescript-eslint/only-throw-error -- padrão do TanStack Router
      throw redirect({ to: "/capture", search: { tab: "list" }, replace: true });
    }
  },
  component: ImportScreen,
});
