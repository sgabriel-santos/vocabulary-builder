import { HttpResponse } from "msw";

import { http } from "@/test/handlers";
import { server } from "@/test/server";

import { fetchClient, meQueryOptions, setUnauthorizedHandler } from "./client";
import { queryClient } from "./query-client";

afterEach(() => {
  queryClient.clear();
});

it.each([
  [500, 2],
  [401, 1],
])("/auth/me com %i faz %i requisição(ões)", async (status, expected) => {
  let calls = 0;
  server.use(
    http.get("/api/v1/auth/me", ({ response }) => {
      calls += 1;
      return response.untyped(HttpResponse.json({}, { status }));
    }),
  );

  await expect(queryClient.query({ ...meQueryOptions(), retryDelay: 0 })).rejects.toThrow();

  expect(calls).toBe(expected);
});

it("senha errada ao ligar o Google não conta como sessão expirada", async () => {
  const onUnauthorized = vi.fn();
  setUnauthorizedHandler(onUnauthorized);
  server.use(
    http.post("/api/v1/auth/google/link", ({ response }) =>
      response.untyped(HttpResponse.json({ detail: "Invalid password" }, { status: 401 })),
    ),
  );

  await expect(
    fetchClient.POST("/api/v1/auth/google/link", { body: { password: "wrong" } }),
  ).rejects.toThrow();

  expect(onUnauthorized).not.toHaveBeenCalled();
});
