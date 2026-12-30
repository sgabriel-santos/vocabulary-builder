import type { QueryClient } from "@tanstack/react-query";
import { redirect } from "@tanstack/react-router";

import { isUnauthorized, meQueryOptions } from "@/api/client";
import { setMonitoringUser } from "@/lib/monitoring";

/** `beforeLoad` das rotas com sessão: sem ela, vai ao login e volta depois. */
export async function requireUser(queryClient: QueryClient, href: string): Promise<void> {
  try {
    // staleTime "static": usa o usuário em cache se houver; só busca na primeira vez.
    // gcTime infinito: descartado o cache, navegar sem rede cairia no login.
    const user = await queryClient.query({
      ...meQueryOptions(),
      staleTime: "static",
      gcTime: Infinity,
    });
    setMonitoringUser(user.id);
  } catch (error) {
    if (!isUnauthorized(error)) throw error;
    // eslint-disable-next-line @typescript-eslint/only-throw-error -- padrão do TanStack Router
    throw redirect({ to: "/login", search: { redirect: href } });
  }
}
