import { createFileRoute, Outlet, redirect } from "@tanstack/react-router";

import { meQueryOptions } from "@/api/client";
import { AppShell } from "@/components/layout/AppShell";
import { ReminderSync } from "@/features/reminders/ReminderSync";
import { TimeZoneSync } from "@/features/time-zone/TimeZoneSync";
import { setMonitoringUser } from "@/lib/monitoring";

export const Route = createFileRoute("/_authenticated")({
  beforeLoad: async ({ context, location }) => {
    try {
      // staleTime "static": usa o usuário em cache se houver; só busca na primeira vez.
      // gcTime infinito: descartado o cache, navegar sem rede cairia no login.
      const user = await context.queryClient.query({
        ...meQueryOptions(),
        staleTime: "static",
        gcTime: Infinity,
      });
      setMonitoringUser(user.id);
    } catch {
      // eslint-disable-next-line @typescript-eslint/only-throw-error -- padrão do TanStack Router
      throw redirect({ to: "/login", search: { redirect: location.href } });
    }
  },
  component: AuthenticatedLayout,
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
