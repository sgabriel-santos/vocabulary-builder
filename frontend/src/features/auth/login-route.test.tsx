import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRouter, RouterProvider } from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { routeTree } from "@/routeTree.gen";
import { http } from "@/test/handlers";
import { server } from "@/test/server";

describe("rota /login", () => {
  it.each([
    ["%2Fterms", "/terms"],
    ["%2Flogin%3Fredirect%3D%252Fterms", "/"],
    ["https%3A%2F%2Fevil.example%2Fterms", "/"],
  ])("com redirect=%s, vai para %s depois de entrar", async (redirect, expected) => {
    server.use(
      http.post("/api/v1/auth/login", ({ response }) => response(204).empty()),
      http.get("/api/v1/auth/me", ({ response }) =>
        response(200).json({ id: "u1", email: "dev@example.com" }),
      ),
    );
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const history = createMemoryHistory({ initialEntries: [`/login?redirect=${redirect}`] });
    const router = createRouter({ routeTree, history, context: { queryClient } });
    render(
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>,
    );
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText("E-mail"), "dev@example.com");
    await user.type(screen.getByLabelText("Senha"), "dev-password-123");
    await user.click(screen.getByRole("button", { name: "Entrar" }));

    await vi.waitFor(() => {
      expect(history.location.pathname).toBe(expected);
    });
  });
});
