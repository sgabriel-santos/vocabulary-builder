import { http, HttpResponse } from "msw";

import { server } from "@/test/server";

import { fetchWithTimeout, RequestTimeoutError, timeoutFor } from "./request-timeout";

const URL_UNDER_TEST = `${window.location.origin}/api/v1/slow`;

describe("timeoutFor", () => {
  it.each([
    ["GET", "/api/v1/terms", 10_000],
    ["POST", "/api/v1/cards/1/reviews", 10_000],
    ["GET", "/api/v1/auth/me", 10_000],
    ["POST", "/api/v1/cards/1/exercise/reveal", 10_000],
    ["POST", "/api/v1/cards/1/exercise/hint", 10_000],
    ["POST", "/api/v1/terms/bulk", 30_000],
    ["POST", "/api/v1/terms/suggestions", 40_000],
    ["POST", "/api/v1/terms/from-portuguese", 10_000],
    ["POST", "/api/v1/terms/bulk/preview", 30_000],
    ["POST", "/api/v1/terms/1/merge", 30_000],
    ["POST", "/api/v1/terms/1/merge/dismiss", 10_000],
    ["POST", "/api/v1/practice/attempts", 60_000],
    ["PUT", "/api/v1/practice/attempts/1/recording", 60_000],
    ["GET", "/api/v1/audio/1", 20_000],
  ])("%s %s", (method, pathname, ms) => {
    expect(timeoutFor(method, pathname)).toBe(ms);
  });
});

describe("fetchWithTimeout", () => {
  it("devolve a resposta com o corpo", async () => {
    server.use(http.get(URL_UNDER_TEST, () => HttpResponse.json({ ok: true }, { status: 201 })));

    const response = await fetchWithTimeout(new Request(URL_UNDER_TEST));

    expect(response.status).toBe(201);
    await expect(response.json()).resolves.toEqual({ ok: true });
  });

  it("aceita resposta sem corpo", async () => {
    server.use(http.get(URL_UNDER_TEST, () => new HttpResponse(null, { status: 204 })));

    await expect(fetchWithTimeout(new Request(URL_UNDER_TEST))).resolves.toMatchObject({
      status: 204,
    });
  });

  it("estoura antes da resposta", async () => {
    server.use(http.get(URL_UNDER_TEST, () => new Promise<never>(() => undefined)));

    await expect(fetchWithTimeout(new Request(URL_UNDER_TEST), 20)).rejects.toBeInstanceOf(
      RequestTimeoutError,
    );
  });

  it("estoura durante a leitura do corpo", async () => {
    server.use(http.get(URL_UNDER_TEST, () => new HttpResponse(new ReadableStream())));

    await expect(fetchWithTimeout(new Request(URL_UNDER_TEST), 20)).rejects.toBeInstanceOf(
      RequestTimeoutError,
    );
  });

  it("cancelamento por quem chamou continua AbortError", async () => {
    server.use(http.get(URL_UNDER_TEST, () => new Promise<never>(() => undefined)));
    const controller = new AbortController();
    const request = new Request(URL_UNDER_TEST, { signal: controller.signal });

    const response = fetchWithTimeout(request);
    controller.abort();

    await expect(response).rejects.toMatchObject({ name: "AbortError" });
  });
});
