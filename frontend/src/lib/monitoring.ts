/**
 * Envio de erros e tempos ao Sentry (ADR 0025). Sem DSN, nada é iniciado. Único arquivo que
 * importa o `@sentry/react`.
 *
 * Tudo o que sai é reconstruído a partir de listas do que é permitido: um campo novo do SDK
 * não chega ao Sentry até entrar numa delas.
 */
import * as Sentry from "@sentry/react";
import type { AnyRouter } from "@tanstack/react-router";

export type RequestFailureKind = "timeout" | "network" | "http_5xx";

export interface RequestFailure {
  kind: RequestFailureKind;
  method: string;
  url: string;
  waitedMs: number;
}

interface MonitoringOptions {
  dsn: string | undefined;
  release?: string | undefined;
  transport?: Sentry.BrowserOptions["transport"];
}

const REQUEST_FAILED = "request_failed";
const CHUNK_FAILED = "chunk_failed";
const UNMATCHED = "unmatched";
const FAILURE_INTERVAL_MS = 60_000;
const ID_SEGMENT =
  /\/(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|\d+)(?=\/|$)/gi;

// Metadados que o próprio SDK anexa aos spans, mais o que descreve a requisição.
const SPAN_ATTRIBUTES = [
  "sentry.environment",
  "sentry.release",
  "sentry.sdk.name",
  "sentry.sdk.version",
  "sentry.op",
  "sentry.origin",
  "sentry.segment.id",
  "sentry.segment.name.source",
  "sentry.trace.parent_span_id",
  "user.id",
  "http.request.method",
  "http.response.status_code",
];
const EVENT_KEYS = [
  "event_id",
  "timestamp",
  "level",
  "platform",
  "release",
  "environment",
  "sdk",
  "fingerprint",
] as const;
const TRACE_KEYS = ["trace_id", "span_id", "parent_span_id", "op", "status", "origin"] as const;
const FRAME_KEYS = ["function", "module", "lineno", "colno", "in_app"] as const;

type BeforeSend = NonNullable<Sentry.BrowserOptions["beforeSend"]>;
type ErrorEvent = Parameters<BeforeSend>[0];
type Span = Parameters<NonNullable<Sentry.BrowserOptions["beforeSendSpan"]>>[0];

let visibleSince = Date.now();
const lastReported = new Map<string, number>();
const requestErrors = new WeakSet<Error>();

function onVisibilityChange(): void {
  if (document.visibilityState === "visible") visibleSince = Date.now();
}

export function initMonitoring(
  router: AnyRouter,
  { dsn, release, transport }: MonitoringOptions = {
    dsn: import.meta.env.VITE_SENTRY_DSN as string | undefined,
    release: import.meta.env.VITE_RELEASE as string | undefined,
  },
): void {
  if (!dsn) return;
  visibleSince = Date.now();
  lastReported.clear();
  document.addEventListener("visibilitychange", onVisibilityChange);

  // Só as rotas conhecidas dão nome a telas: o endereço pedido pode conter o que foi digitado.
  const routeName = (value: unknown) =>
    typeof value === "string" && Object.hasOwn(router.routesById, value) ? value : UNMATCHED;

  Sentry.init({
    dsn,
    environment: import.meta.env.MODE,
    ...(release && { release }),
    transport: transport ?? Sentry.makeBrowserOfflineTransport(Sentry.makeFetchTransport),
    // Só as integrações listadas: as padrão registram cliques e console, que contêm termos.
    defaultIntegrations: false,
    integrations: [
      Sentry.eventFiltersIntegration(),
      Sentry.functionToStringIntegration(),
      Sentry.browserApiErrorsIntegration(),
      Sentry.globalHandlersIntegration(),
      Sentry.linkedErrorsIntegration(),
      Sentry.dedupeIntegration(),
      Sentry.httpContextIntegration(),
      // Sem interações, recursos nem métricas da página: os nomes saem de elementos da tela.
      Sentry.tanstackRouterBrowserTracingIntegration(router, {
        enableLongTask: false,
        enableLongAnimationFrame: false,
        webVitals: { ignore: ["cls", "inp", "lcp"] },
        ignoreResourceSpans: ["resource."],
        linkPreviousTrace: "off",
        traceXHR: false,
        // Os tempos por fase seriam descartados, e esperar por eles atrasa o fim do span.
        enableHTTPTimings: false,
      }),
    ],
    tracesSampleRate: 1,
    tracePropagationTargets: [/^\/api\//],
    maxBreadcrumbs: 0,
    sendClientReports: false,
    dataCollection: {
      userInfo: false,
      cookies: false,
      httpHeaders: false,
      httpBodies: [],
      urlQueryParams: false,
      genAI: { inputs: false, outputs: false },
    },
    beforeSend: (event, { originalException: error }) =>
      error instanceof Error && requestErrors.has(error) ? null : cleanEvent(event, routeName),
    beforeSendSpan: (span) => cleanSpan(span, routeName),
    beforeSendLog: () => null,
    beforeSendMetric: () => null,
    beforeBreadcrumb: () => null,
  });
}

/** Ligado ao `createRoot`: sem estes, os erros que o React captura não chegam ao Sentry. */
export const reactErrorHandlers = {
  onUncaughtError: Sentry.reactErrorHandler(logError),
  onCaughtError: Sentry.reactErrorHandler(logError),
  onRecoverableError: Sentry.reactErrorHandler(logError),
};

function logError(error: unknown): void {
  console.error(error);
}

/** Identifica a conta só pelo id interno. */
export function setMonitoringUser(id: string | null): void {
  Sentry.setUser(id === null ? null : { id });
}

/**
 * A falha de uma requisição já sai como `request_failed`, e sem internet não sai. Se o mesmo erro
 * chegar a uma tela, não é enviado de novo.
 */
export function ignoreRequestError(error: unknown): void {
  if (error instanceof Error) requestErrors.add(error);
}

export function reportRequestFailure({ kind, method, url, waitedMs }: RequestFailure): void {
  if (!Sentry.getClient() || !navigator.onLine) return;
  const route = apiRoute(url);
  const group = [kind, method, route];
  const key = group.join(" ");
  const now = Date.now();
  if (now - (lastReported.get(key) ?? -Infinity) < FAILURE_INTERVAL_MS) return;
  lastReported.set(key, now);

  const { connection } = navigator as { connection?: { effectiveType?: string } };
  Sentry.captureMessage(REQUEST_FAILED, {
    level: "error",
    fingerprint: [REQUEST_FAILED, ...group],
    tags: { kind, method, route },
    contexts: {
      request_failure: {
        waited_ms: Math.round(waitedMs),
        since_visible_ms: now - visibleSince,
        ...(connection?.effectiveType && { connection: connection.effectiveType }),
      },
    },
  });
}

/** Um arquivo do app não carregou. Do erro sai só o nome do arquivo, gerado no build. */
export function reportChunkFailure(error: unknown): void {
  if (!Sentry.getClient() || !navigator.onLine) return;
  const message = error instanceof Error ? error.message : "";
  const file = /\/assets\/[\w.-]+/.exec(message)?.[0] ?? UNMATCHED;
  Sentry.captureMessage(CHUNK_FAILED, {
    level: "error",
    fingerprint: [CHUNK_FAILED],
    tags: { file },
  });
}

/** Rota da API com os ids trocados por `{id}`, sem query string. */
function apiRoute(url: unknown): string {
  if (typeof url !== "string") return UNMATCHED;
  const { origin, pathname } = new URL(url, window.location.origin);
  if (origin !== window.location.origin || !pathname.startsWith("/api/")) return UNMATCHED;
  return pathname.replace(ID_SEGMENT, "/{id}");
}

function pick(source: object, keys: readonly string[]): Record<string, unknown> {
  return Object.fromEntries(Object.entries(source).filter(([key]) => keys.includes(key)));
}

function withoutQuery(value: string | undefined): string | undefined {
  return value?.split(/[?#]/)[0];
}

/**
 * De uma pilha, só os arquivos do build: sem pilha nem arquivo, o SDK usa o endereço da tela, que
 * pode levar o token do convite.
 */
function appFile(value: string | undefined): string | undefined {
  const file = withoutQuery(value);
  return file && new URL(file, window.location.origin).pathname.startsWith("/assets/")
    ? file
    : undefined;
}

function cleanEvent(event: ErrorEvent, routeName: (value: unknown) => string): ErrorEvent {
  const clean = pick(event, EVENT_KEYS) as unknown as ErrorEvent;
  clean.tags = pick(event.tags ?? {}, ["kind", "method", "route", "file"]) as NonNullable<
    ErrorEvent["tags"]
  >;
  clean.transaction = routeName(event.transaction);
  // O navegador e o sistema saem do `User-Agent`.
  clean.request = { headers: { "User-Agent": navigator.userAgent } };
  if (event.message === REQUEST_FAILED || event.message === CHUNK_FAILED) {
    clean.message = event.message;
  }
  if (event.user?.id) clean.user = { id: event.user.id };
  const { trace, request_failure: failure } = event.contexts ?? {};
  clean.contexts = {
    ...(trace && { trace: pick(trace, TRACE_KEYS) as unknown as typeof trace }),
    ...(failure && { request_failure: failure }),
  };
  // Liga a pilha minificada aos source maps.
  if (event.debug_meta?.images) {
    clean.debug_meta = {
      images: event.debug_meta.images.map((image) =>
        image.type === "sourcemap"
          ? { ...image, code_file: withoutQuery(image.code_file) ?? "" }
          : image,
      ),
    };
  }
  if (event.exception?.values) {
    // Sem a mensagem: a de qualquer exceção pode repetir o que o usuário digitou.
    clean.exception = {
      values: event.exception.values.map(({ type, mechanism, stacktrace }) => ({
        ...(type && { type }),
        ...(mechanism && { mechanism: { type: mechanism.type, handled: mechanism.handled } }),
        ...(stacktrace?.frames && {
          stacktrace: {
            frames: stacktrace.frames.map((frame) => ({
              ...pick(frame, FRAME_KEYS),
              filename: appFile(frame.filename),
              abs_path: appFile(frame.abs_path),
            })),
          },
        }),
      })),
    };
  }
  return clean;
}

function cleanSpan(span: Span, routeName: (value: unknown) => string): Span {
  const { trace_id, span_id, parent_span_id, start_timestamp, end_timestamp } = span;
  const safe = {
    trace_id,
    span_id,
    ...(parent_span_id && { parent_span_id }),
    start_timestamp,
    ...(end_timestamp && { end_timestamp }),
    status: span.status,
    is_segment: span.is_segment,
  };
  // Se este callback levantar, o SDK envia o span original: na falha, sai um span vazio.
  try {
    const source = span.attributes;
    const attributes: Span["attributes"] = pick(source, SPAN_ATTRIBUTES);
    const op = typeof source["sentry.op"] === "string" ? source["sentry.op"] : "span";
    let name = op;
    if (op === "http.client") {
      const route = apiRoute(source["url.full"] ?? source["http.url"] ?? source.url);
      const method = source["http.request.method"] ?? source["http.method"];
      name = `${typeof method === "string" ? method : "HTTP"} ${route}`;
      attributes["http.route"] = route;
    } else if (span.is_segment) {
      name = routeName(span.name);
    }
    if ("sentry.segment.name" in source) {
      attributes["sentry.segment.name"] = span.is_segment
        ? name
        : routeName(source["sentry.segment.name"]);
    }
    if (span.is_segment) attributes["user_agent.original"] = navigator.userAgent;
    return { ...safe, name, attributes };
  } catch {
    return { ...safe, name: "span", attributes: {} };
  }
}
