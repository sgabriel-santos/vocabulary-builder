import { fetchClient } from "@/api/client";
import { http } from "@/test/handlers";
import { server } from "@/test/server";
import { HttpResponse } from "msw";

import { router } from "./router";

describe("sessão expirada", () => {
  it("vários 401 juntos levam ao login guardando a página de origem uma vez só", async () => {
    server.use(
      http.get("/api/v1/progress", ({ response }) =>
        response.untyped(HttpResponse.json({ detail: "Not authenticated" }, { status: 401 })),
      ),
    );
    router.history.push("/terms?q=give");

    await Promise.allSettled(Array.from({ length: 4 }, () => fetchClient.GET("/api/v1/progress")));

    expect(router.history.location.pathname).toBe("/login");
    expect(new URLSearchParams(router.history.location.search).get("redirect")).toBe(
      "/terms?q=give",
    );
  });
});
