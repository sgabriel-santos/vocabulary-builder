import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRouter, RouterProvider } from "@tanstack/react-router";
import { act, render, screen } from "@testing-library/react";
import { toast } from "sonner";

import { routeTree } from "@/routeTree.gen";
import { http } from "@/test/handlers";
import { server } from "@/test/server";
import { mockDesktop } from "@/test/viewport";

async function toasterOffset(path: string) {
  server.use(
    http.get("/api/v1/auth/me", ({ response }) =>
      response(200).json({ id: "u1", email: "dev@example.com" }),
    ),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const history = createMemoryHistory({ initialEntries: [path] });
  const router = createRouter({ routeTree, history, context: { queryClient } });
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  // As rotas são carregadas sob demanda: a primeira demora com a suíte em paralelo.
  await screen.findByRole("main", undefined, { timeout: 10_000 });
  act(() => {
    toast("Aviso");
  });
  const toaster = (await screen.findByText("Aviso")).closest("[data-sonner-toaster]");
  return toaster?.getAttribute("style") ?? "";
}

describe("posição dos avisos", () => {
  it("na revisão ficam acima da faixa de notas também no desktop", async () => {
    mockDesktop();

    expect(await toasterOffset("/review")).toContain(
      "--offset-bottom: calc(max(108px, var(--action-band-height, 0px) + 1rem)",
    );
  });

  it("nas outras telas do desktop ficam perto da borda", async () => {
    mockDesktop();

    expect(await toasterOffset("/")).toContain("--offset-bottom: calc(24px");
  });

  it("no celular ficam acima da barra de navegação", async () => {
    expect(await toasterOffset("/")).toContain("--mobile-offset-bottom: calc(88px");
  });
});
