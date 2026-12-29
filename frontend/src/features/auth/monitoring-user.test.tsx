import { createMemoryHistory, createRouter } from "@tanstack/react-router";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { fetchClient } from "@/api/client";
import { queryClient } from "@/api/query-client";
import { setMonitoringUser } from "@/lib/monitoring";
import "@/router"; // registra o que fazer no 401
import { routeTree } from "@/routeTree.gen";
import { http } from "@/test/handlers";
import { server } from "@/test/server";
import { renderWithRouter } from "@/test/render";

import { useLogout } from "./useLogout";

vi.mock("@/lib/monitoring", () => ({
  setMonitoringUser: vi.fn(),
  reportRequestFailure: vi.fn(),
}));

const USER_ID = "11111111-1111-4111-8111-111111111111";

afterEach(() => {
  queryClient.clear();
  vi.mocked(setMonitoringUser).mockClear();
});

function LogoutButton() {
  const logout = useLogout();
  return (
    <button
      type="button"
      onClick={() => {
        logout.mutate({});
      }}
    >
      Sair
    </button>
  );
}

it("define a conta ao carregar /auth/me", async () => {
  server.use(
    http.get("/api/v1/auth/me", ({ response }) =>
      response.untyped(HttpResponse.json({ id: USER_ID, email: "voce@exemplo.com" })),
    ),
  );
  const router = createRouter({
    routeTree,
    context: { queryClient },
    history: createMemoryHistory({ initialEntries: ["/settings"] }),
  });

  await router.load();

  expect(setMonitoringUser).toHaveBeenCalledWith(USER_ID);
});

it("limpa a conta ao sair", async () => {
  server.use(
    http.post("/api/v1/auth/logout", ({ response }) =>
      response.untyped(new HttpResponse(null, { status: 204 })),
    ),
  );
  await renderWithRouter(<LogoutButton />);

  await userEvent.click(screen.getByRole("button", { name: "Sair" }));

  await waitFor(() => {
    expect(setMonitoringUser).toHaveBeenCalledWith(null);
  });
});

it("limpa a conta quando a sessão expira", async () => {
  server.use(
    http.get("/api/v1/progress", ({ response }) =>
      response.untyped(HttpResponse.json({ detail: "Not authenticated" }, { status: 401 })),
    ),
  );

  await expect(fetchClient.GET("/api/v1/progress")).rejects.toThrow();

  expect(setMonitoringUser).toHaveBeenCalledWith(null);
});
