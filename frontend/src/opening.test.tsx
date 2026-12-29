import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRouter, RouterProvider } from "@tanstack/react-router";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, HttpResponse, http } from "msw";
import { readFileSync } from "node:fs";

import { OpeningScreen } from "@/components/feedback/OpeningScreen";
import { apiError, http as apiHttp } from "@/test/handlers";
import { server } from "@/test/server";

import { routeTree } from "./routeTree.gen";

const USER = { id: "11111111-1111-4111-8111-111111111111", email: "voce@exemplo.com" };
const SLOW = "Está demorando mais que o normal. Ainda tentando…";
const ME = "*/api/v1/auth/me";

function openApp(path = "/capture") {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, retryDelay: 0 } },
  });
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
  return router;
}

const meOk = () => apiHttp.get("/api/v1/auth/me", ({ response }) => response(200).json(USER));
const navigation = () => screen.findByRole("navigation", { name: "Navegação principal" });
const title = (name: string) => screen.findByRole("heading", { name }, { timeout: 8000 });

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe("tela de abertura", () => {
  it("avisa da demora aos 4 s, contados desde a navegação na primeira tela", () => {
    vi.useFakeTimers();
    vi.spyOn(performance, "now").mockReturnValue(1_000);
    const first = render(<OpeningScreen />);
    act(() => {
      vi.advanceTimersByTime(2_999);
    });
    expect(screen.queryByText(SLOW)).not.toBeInTheDocument();
    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(screen.getByText(SLOW)).toBeInTheDocument();
    first.unmount();

    render(<OpeningScreen />);
    act(() => {
      vi.advanceTimersByTime(3_999);
    });
    expect(screen.queryByText(SLOW)).not.toBeInTheDocument();
    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(screen.getByText(SLOW)).toBeInTheDocument();
  });

  it("tem o mesmo desenho da tela estática do index.html", () => {
    const html = readFileSync("index.html", "utf8");
    const page = new DOMParser().parseFromString(html, "text/html");
    const { container } = render(<OpeningScreen />);

    const drawing = (root: Element) =>
      Array.from(root.querySelectorAll(".opening > :not(p, svg), .opening path")).map((node) =>
        node.tagName === "path"
          ? ["d", "fill", "stroke"].map((name) => node.getAttribute(name)).join("|")
          : [node.tagName, node.getAttribute("class"), node.textContent.trim()].join("|"),
      );

    expect(drawing(container)).toHaveLength(6);
    expect(drawing(page.body)).toEqual(drawing(container));
  });

  it("aparece enquanto a sessão não responde", async () => {
    server.use(
      http.get(ME, async () => {
        await delay("infinite");
        return HttpResponse.json(USER);
      }),
    );
    openApp();

    expect(await screen.findByRole("status", { name: "Carregando" })).toBeInTheDocument();
  });
});

describe("app que não abre", () => {
  it("só o 401 leva ao login", async () => {
    server.use(http.get(ME, () => apiError(401, "Not authenticated")));
    const router = openApp();

    await vi.waitFor(() => {
      expect(router.state.location.pathname).toBe("/login");
    });
  });

  it.each([
    ["erro do servidor", () => new HttpResponse(null, { status: 500 })],
    ["falha de rede", () => HttpResponse.error()],
    // O que o `fetchWithTimeout` vê quando o limite estoura (ver request-timeout.test.ts).
    ["sem resposta", () => Promise.reject(new DOMException("timeout", "TimeoutError"))],
  ])("%s: avisa sem trocar a URL", async (_, respond) => {
    server.use(http.get(ME, respond));
    const router = openApp();

    expect(await title("O Nexo não respondeu")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/capture");
  });

  it("'Tentar de novo' abre o app", async () => {
    server.use(http.get(ME, () => new HttpResponse(null, { status: 500 })));
    openApp();
    await title("O Nexo não respondeu");

    server.use(meOk());
    await userEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));

    expect(await navigation()).toBeInTheDocument();
  });

  it("sem internet tem tela própria e abre quando a conexão volta", async () => {
    const onLine = vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    server.use(http.get(ME, () => HttpResponse.error()));
    openApp();
    await title("Você está sem internet");

    server.use(meOk());
    onLine.mockReturnValue(true);
    act(() => {
      window.dispatchEvent(new Event("online"));
    });

    expect(await navigation()).toBeInTheDocument();
  });
});
