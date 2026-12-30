import { createFileRoute, Outlet } from "@tanstack/react-router";

import { OpeningError, OpeningScreen } from "@/components/feedback/OpeningScreen";
import { AppShell } from "@/components/layout/AppShell";
import { requireUser } from "@/features/auth/require-user";
import { ReminderSync } from "@/features/reminders/ReminderSync";
import { TimeZoneSync } from "@/features/time-zone/TimeZoneSync";

export const Route = createFileRoute("/_authenticated")({
  beforeLoad: ({ context, location }) => requireUser(context.queryClient, location.href),
  component: AuthenticatedLayout,
  pendingComponent: OpeningScreen,
  // Sem atraso nem duração mínima: a tela continua a do `index.html` e sai assim que puder.
  pendingMs: 0,
  pendingMinMs: 0,
  errorComponent: OpeningError,
  // Espera e erro no pacote principal: têm de aparecer quando um arquivo não carrega.
  codeSplitGroupings: [["component"]],
});

function AuthenticatedLayout() {
  return (
    <AppShell>
      <ReminderSync />
      <TimeZoneSync />
      <Outlet />
    </AppShell>
  );
}
