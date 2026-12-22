import { onlineManager, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRouter, RouterProvider } from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import { HttpResponse, http } from "msw";

import { meQueryOptions } from "@/api/client";
import { queryClient as appQueryClient } from "@/api/query-client";
import { http as apiHttp } from "@/test/handlers";
import { server } from "@/test/server";

import { routeTree } from "./routeTree.gen";

const ID = "11111111-1111-4111-8111-111111111111";

const PATHS = [
  "/",
  "/review",
  "/streak",
  "/terms",
  `/terms/${ID}`,
  "/practice",
  "/practice/history",
  `/practice/rounds/${ID}`,
  "/settings",
];
const USER = { id: ID, email: "voce@exemplo.com" };

function renderApp(path: string, queryClient: QueryClient) {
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
}

/** O client de produção, sem a espera entre as tentativas. */
function createAppQueryClient() {
  const { queries, mutations } = appQueryClient.getDefaultOptions();
  return new QueryClient({
    defaultOptions: { queries: { ...queries, retryDelay: 0 }, mutations },
  });
}

async function expectErrorAndNavigation() {
  // Prazo maior: a primeira montagem de cada rota passa de 1 s com a máquina ocupada.
  const retry = await screen.findAllByRole("button", { name: "Tentar de novo" }, { timeout: 8000 });
  expect(retry.length).toBeGreaterThan(0);
  expect(screen.getByRole("navigation", { name: "Navegação principal" })).toBeInTheDocument();
}

/** RN-009: com a API fora, cada rota mostra o erro com nova tentativa e mantém a saída. */
describe("falha ao carregar", () => {
  afterEach(() => {
    onlineManager.setOnline(true);
  });

  it.each(PATHS)("%s mostra o erro e a navegação", async (path) => {
    const fail = () => new HttpResponse(null, { status: 500 });
    server.use(
      apiHttp.get("/api/v1/auth/me", ({ response }) => response(200).json(USER)),
      http.all("*/api/v1/*", ({ request }) =>
        request.url.endsWith("/api/v1/auth/me") ? undefined : fail(),
      ),
    );
    renderApp(path, createAppQueryClient());

    await expectErrorAndNavigation();
  });

  it.each(PATHS)("%s sem rede mostra o erro em vez do esqueleto", async (path) => {
    server.use(http.all("*/api/v1/*", () => HttpResponse.error()));
    const queryClient = createAppQueryClient();
    // App já aberto: o usuário está em cache quando a rede cai.
    queryClient.setQueryData(meQueryOptions().queryKey, USER);
    onlineManager.setOnline(false);
    renderApp(path, queryClient);

    await expectErrorAndNavigation();
  });

  it("não descarta o usuário em cache, para navegar sem rede não cair no login", async () => {
    server.use(apiHttp.get("/api/v1/auth/me", ({ response }) => response(200).json(USER)));
    const queryClient = createAppQueryClient();
    renderApp("/capture", queryClient);

    await screen.findByRole("navigation", { name: "Navegação principal" });
    const me = queryClient.getQueryCache().find({ queryKey: meQueryOptions().queryKey });
    expect(me?.gcTime).toBe(Infinity);
  });
});
