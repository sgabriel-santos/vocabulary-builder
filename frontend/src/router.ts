import { createRouter } from "@tanstack/react-router";

import { meQueryOptions, setUnauthorizedHandler } from "@/api/client";
import { queryClient } from "@/api/query-client";
import { signupTransition } from "@/features/signup/step-transition";
import { setMonitoringUser } from "@/lib/monitoring";

import { routeTree } from "./routeTree.gen";

export const router = createRouter({
  routeTree,
  context: { queryClient },
  defaultPreload: "intent",
  // Sem suporte a tipos, o navegador animaria todas as telas, não só o cadastro.
  ...(window.CSS.supports("selector(:active-view-transition-type(a))") && {
    defaultViewTransition: { types: signupTransition },
  }),
});

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}

// Sessão expirada no meio do uso: esquece o usuário e volta ao login.
setUnauthorizedHandler(() => {
  setMonitoringUser(null);
  queryClient.removeQueries({ queryKey: meQueryOptions().queryKey });
  // Várias requisições recebem 401 juntas: só a primeira sabe de onde o usuário saiu.
  // O `history` muda na hora; `router.state` só depois que a navegação carrega.
  const { pathname, href } = router.history.location;
  if (pathname === "/login") return;
  void router.navigate({
    to: "/login",
    search: { redirect: href },
  });
});
