import { HttpResponse } from "msw";

import { http } from "@/test/handlers";
import { server } from "@/test/server";

import { meQueryOptions } from "./client";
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
