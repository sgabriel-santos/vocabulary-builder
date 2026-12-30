import { createMemoryHistory, createRouter } from "@tanstack/react-router";
import { http, HttpResponse } from "msw";

import { fetchWithTimeout } from "@/api/request-timeout";
import { routeTree } from "@/routeTree.gen";
import { server } from "@/test/server";
import { queryClient } from "@/api/query-client";

import { initMonitoring, reportChunkFailure, setMonitoringUser } from "./monitoring";

const USER_ID = "11111111-1111-4111-8111-111111111111";
const TERM_ID = "22222222-2222-4222-8222-222222222222";
const MARKERS = [
  "marker@example.com",
  "marker-term",
  "marker-phrase",
  "marker-cookie",
  "marker-search",
];

const envelopes: string[] = [];
const sent = () => envelopes.join("\n");
const url = (path: string) => `${window.location.origin}${path}`;
const occurrences = (text: string) => sent().split(text).length - 1;

const router = createRouter({
  routeTree,
  context: { queryClient },
  history: createMemoryHistory({ initialEntries: ["/terms?q=marker-search"] }),
});

async function flush() {
  const Sentry = await import("@sentry/react");
  await Sentry.flush(2_000);
}

beforeAll(() => {
  // O SDK só instrumenta um `fetch` que pareça nativo, e o do MSW não parece.
  globalThis.fetch.toString = () => "function fetch() { [native code] }";
  window.history.replaceState(null, "", "/terms?q=marker-search");
  document.cookie = "session=marker-cookie";
  initMonitoring(router, {
    dsn: "https://key@o1.ingest.de.sentry.io/1",
    release: "abc123",
    transport: () => ({
      send: (envelope) => {
        envelopes.push(JSON.stringify(envelope));
        return Promise.resolve({});
      },
      flush: () => Promise.resolve(true),
    }),
  });
});

beforeEach(async () => {
  await flush();
  envelopes.length = 0;
});

afterAll(() => {
  window.history.replaceState(null, "", "/");
});

it("erros, requisições e telas não levam dados do usuário", async () => {
  setMonitoringUser(USER_ID);
  server.use(
    http.get(url("/api/v1/auth/me"), () =>
      HttpResponse.json({ id: USER_ID, email: "marker@example.com" }),
    ),
    http.post(url("/api/v1/terms"), () =>
      HttpResponse.json({ detail: "marker-phrase" }, { status: 500 }),
    ),
    http.get(url("/api/v1/terms"), () => HttpResponse.json({ items: ["marker-term"] })),
  );

  await router.load();
  await router.navigate({ to: "/terms", search: { q: "marker-search" } as never });
  console.log("marker-term");
  document.body.innerHTML = '<button aria-label="Ouvir marker-term">x</button>';
  document.querySelector("button")?.click();
  await fetchWithTimeout(new Request(url("/api/v1/terms?q=marker-search")));
  await fetchWithTimeout(
    new Request(url("/api/v1/terms"), {
      method: "POST",
      body: JSON.stringify({ text: "marker-term", email: "marker@example.com" }),
      headers: { "X-Test": "marker-phrase" },
    }),
  );
  window.dispatchEvent(
    new ErrorEvent("error", { error: new TypeError("marker-phrase marker@example.com") }),
  );
  const Sentry = await import("@sentry/react");
  Sentry.captureException(new Error("marker-phrase"));
  // Os spans de página terminam quando a página fica ociosa.
  window.dispatchEvent(new Event("pagehide"));
  await flush();

  expect(sent()).toContain("http.client");
  expect(sent()).toContain("request_failed");
  expect(sent()).toContain("TypeError");
  expect(sent()).toContain(USER_ID);
  expect(sent()).toContain("abc123");
  expect(sent()).toContain("/api/v1/terms");
  expect(sent()).toContain(navigator.userAgent);
  // Requisição fora de uma tela em carregamento: o span vira a raiz do próprio rastro.
  await new Promise((resolve) => setTimeout(resolve, 1_500));
  await fetchWithTimeout(new Request(url("/api/v1/terms?q=marker-search")));
  await flush();
  for (const marker of MARKERS) expect(sent()).not.toContain(marker);
});

it("telas conhecidas saem com o nome da rota", async () => {
  const Sentry = await import("@sentry/react");
  await router.navigate({ to: "/settings" });
  Sentry.captureException(new Error("a"));
  // O span da navegação termina quando a página fica ociosa.
  await new Promise((resolve) => setTimeout(resolve, 1_500));
  await flush();

  expect(sent()).toContain('"transaction":"/_authenticated/settings"');
  expect(sent()).toContain('"name":"/_authenticated/settings"');
});

it("relata com a rota sem ids e sem query string, uma vez por minuto", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  try {
    const path = `/api/v1/terms/${TERM_ID}/sentences/7`;
    server.use(http.get(url(path), () => HttpResponse.json({}, { status: 503 })));
    const call = () => fetchWithTimeout(new Request(url(`${path}?q=marker-search`)));

    await call();
    await call();
    await flush();
    expect(occurrences('"message":"request_failed"')).toBe(1);
    expect(sent()).toContain('"route":"/api/v1/terms/{id}/sentences/{id}"');
    expect(sent()).toContain('"kind":"http_5xx"');
    expect(sent()).toContain("waited_ms");
    expect(sent()).toContain("since_visible_ms");
    expect(sent()).not.toContain("marker-search");

    vi.advanceTimersByTime(60_000);
    await call();
    await flush();
    expect(occurrences('"message":"request_failed"')).toBe(2);
  } finally {
    vi.useRealTimers();
  }
});

it("relata a tentativa que falha, mesmo que a seguinte dê certo", async () => {
  server.use(
    http.get(url("/api/v1/progress"), () => HttpResponse.error(), { once: true }),
    http.get(url("/api/v1/progress"), () => HttpResponse.json({})),
  );
  const call = () => fetchWithTimeout(new Request(url("/api/v1/progress")));

  await expect(call()).rejects.toThrow();
  await expect(call()).resolves.toMatchObject({ status: 200 });
  await flush();

  expect(occurrences('"message":"request_failed"')).toBe(1);
  expect(sent()).toContain('"kind":"network"');
});

it("a falha de rede que chega a uma tela não é enviada como erro", async () => {
  const Sentry = await import("@sentry/react");
  const capture = Sentry.reactErrorHandler();
  server.use(http.get(url("/api/v1/auth/me"), () => HttpResponse.error()));
  const online = vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
  try {
    const error: unknown = await fetchWithTimeout(new Request(url("/api/v1/auth/me"))).catch(
      (e: unknown) => e,
    );
    expect(error).toBeInstanceOf(TypeError);
    capture(error, { componentStack: "" });
    await flush();
    expect(sent()).not.toContain('"exception"');
    expect(sent()).not.toContain("request_failed");

    capture(new TypeError("outro"), { componentStack: "" });
    await flush();
    expect(sent()).toContain('"type":"TypeError"');
  } finally {
    online.mockRestore();
  }
});

it("relata o tempo limite", async () => {
  server.use(http.get(url("/api/v1/settings"), () => new Promise<never>(() => undefined)));

  await expect(fetchWithTimeout(new Request(url("/api/v1/settings")), 20)).rejects.toThrow();
  await flush();

  expect(sent()).toContain('"kind":"timeout"');
});

it("sem internet ou com cancelamento, não relata", async () => {
  server.use(http.get(url("/api/v1/languages"), () => HttpResponse.error()));
  const onLine = vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
  await expect(fetchWithTimeout(new Request(url("/api/v1/languages")))).rejects.toThrow();
  onLine.mockRestore();

  const controller = new AbortController();
  controller.abort();
  await expect(
    fetchWithTimeout(new Request(url("/api/v1/languages"), { signal: controller.signal })),
  ).rejects.toThrow();
  await flush();

  expect(occurrences('"message":"request_failed"')).toBe(0);
});

it("arquivo que não carregou sai só com o nome do arquivo", async () => {
  reportChunkFailure(
    new TypeError(
      "Failed to fetch dynamically imported module: https://marker-phrase/assets/review-a_B1-2.js?q=marker-search",
    ),
  );
  reportChunkFailure(new Error("marker-term"));
  await flush();

  expect(occurrences('"message":"chunk_failed"')).toBe(2);
  expect(sent()).toContain('"file":"/assets/review-a_B1-2.js"');
  expect(sent()).toContain('"file":"unmatched"');
  for (const marker of MARKERS) expect(sent()).not.toContain(marker);
});

it("a conta sai dos eventos depois de sair", async () => {
  const Sentry = await import("@sentry/react");
  setMonitoringUser(USER_ID);
  Sentry.captureException(new Error("a"));
  await flush();
  expect(sent()).toContain(USER_ID);

  envelopes.length = 0;
  setMonitoringUser(null);
  Sentry.captureException(new RangeError("b"));
  await flush();
  expect(sent()).toContain("RangeError");
  expect(sent()).not.toContain(USER_ID);
});

it("os cabeçalhos de rastreio vão para a API sem perder os da requisição", async () => {
  let headers = new Headers();
  server.use(
    http.post(url("/api/v1/reminders/offers"), ({ request }) => {
      headers = request.headers;
      return HttpResponse.json({});
    }),
  );

  await fetchWithTimeout(
    new Request(url("/api/v1/reminders/offers"), {
      method: "POST",
      body: "{}",
      headers: { "Content-Type": "application/json" },
    }),
  );

  expect(headers.get("sentry-trace")).not.toBeNull();
  expect(headers.get("content-type")).toBe("application/json");
});

it("de uma pilha saem só os arquivos do app, nunca o endereço da tela", async () => {
  const token = "marker-invite-token";
  window.history.replaceState(null, "", `/invite/${token}`);
  try {
    // Sem erro nem arquivo, o SDK põe o endereço da tela no lugar do nome do arquivo.
    window.dispatchEvent(new ErrorEvent("error", { message: "falha" }));
    const error = new SyntaxError("x");
    error.stack = `SyntaxError: x\n    at run (${url("/assets/index-a1.js?q=marker-search")}:1:2)`;
    const Sentry = await import("@sentry/react");
    Sentry.captureException(error);
    await flush();

    expect(occurrences('"exception"')).toBe(2);
    expect(sent()).toContain(`"filename":"${url("/assets/index-a1.js")}"`);
    expect(sent()).not.toContain(token);
    expect(sent()).not.toContain("marker-search");
  } finally {
    window.history.replaceState(null, "", "/terms?q=marker-search");
  }
});
