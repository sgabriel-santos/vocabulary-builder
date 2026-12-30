import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRouter, RouterProvider } from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";

import { routeTree } from "./routeTree.gen";

// Arquivo próprio: o router guarda o arquivo da rota já carregado, e a falha só aparece sem ele.
it("abrindo direto no login, a tela de abertura fica até ele aparecer", async () => {
  const queryClient = new QueryClient();
  const router = createRouter({
    routeTree,
    context: { queryClient },
    history: createMemoryHistory({ initialEntries: ["/login"] }),
  });
  const container = document.body.appendChild(document.createElement("div"));
  container.innerHTML = '<div class="opening"></div>';

  const seen: string[] = [];
  const observer = new MutationObserver(() => {
    const state = container.querySelector(".opening")
      ? "opening"
      : container.querySelector("main")
        ? "login"
        : "blank";
    if (seen.at(-1) !== state) seen.push(state);
  });
  observer.observe(container, { childList: true, subtree: true });

  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
    { container },
  );
  await screen.findByRole("button", { name: "Entrar" }, { timeout: 8000 });
  observer.disconnect();

  expect(seen).toEqual(["opening", "login"]);
});
