import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRouter, RouterProvider } from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { routeTree } from "@/routeTree.gen";
import { http } from "@/test/handlers";
import { server } from "@/test/server";
import { mockDesktop } from "@/test/viewport";

/** Rotas reais, para valerem a validação da busca e os redirecionamentos. */
async function renderAt(path: string) {
  server.use(
    http.get("/api/v1/auth/me", ({ response }) =>
      response(200).json({ id: "u1", email: "dev@example.com" }),
    ),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const router = createRouter({
    routeTree,
    context: { queryClient },
    history: createMemoryHistory({ initialEntries: [path] }),
  });
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  // As rotas são carregadas sob demanda: a primeira demora com a suíte em paralelo.
  await screen.findByRole("main", undefined, { timeout: 10_000 });
  return router;
}

describe("Captura no celular", () => {
  it("tem as abas e mantém o texto ao trocar", async () => {
    const router = await renderAt("/capture");
    const user = userEvent.setup();

    expect(await screen.findByRole("tab", { name: "Um termo" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await user.type(screen.getByLabelText("Termo"), "count on");
    await user.click(screen.getByRole("tab", { name: "Lista" }));
    expect(screen.queryByRole("link", { name: /Escreva em português/ })).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Termos, um por linha"), "give up");
    expect(router.state.location.search).toEqual({ tab: "list" });
    await user.click(screen.getByRole("tab", { name: "Um termo" }));

    expect(screen.getByLabelText("Termo")).toHaveValue("count on");
    expect(screen.getByLabelText("Termos, um por linha")).toHaveValue("give up");
    expect(screen.getByRole("link", { name: /Escreva em português/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Fechar" })).toHaveAttribute("href", "/");
    expect(await screen.findByText("Inglês")).toBeInTheDocument();
  });

  it("?term preenche o campo sem salvar", async () => {
    let posts = 0;
    server.use(
      http.post("/api/v1/terms", ({ response }) => {
        posts += 1;
        return response.untyped(Response.error());
      }),
    );
    await renderAt("/capture?term=serendipity");

    expect(await screen.findByLabelText("Termo")).toHaveValue("serendipity");
    expect(posts).toBe(0);
  });

  it("leva /import para a aba Lista", async () => {
    const router = await renderAt("/import");

    expect(await screen.findByRole("tab", { name: "Lista" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(router.state.location.pathname).toBe("/capture");
    expect(router.state.location.search).toEqual({ tab: "list" });
  });
});

describe("Captura no desktop", () => {
  it("não tem abas e mostra os detalhes abertos", async () => {
    mockDesktop();
    await renderAt("/capture");

    expect(await screen.findByRole("heading", { name: "Adicionar termo" })).toBeInTheDocument();
    expect(screen.queryByRole("tab")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Notas")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Importe uma lista" })).toHaveAttribute(
      "href",
      "/import",
    );
  });

  it("leva /capture?tab=list para /import", async () => {
    mockDesktop();
    const router = await renderAt("/capture?tab=list");

    expect(await screen.findByRole("heading", { name: "Importar lista" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/import");
  });
});
