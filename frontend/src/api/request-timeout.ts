import {
  ignoreRequestError,
  reportRequestFailure,
  type RequestFailureKind,
} from "@/lib/monitoring";

/** A API não respondeu dentro do limite; o cancelamento por quem chamou continua `AbortError`. */
export class RequestTimeoutError extends Error {
  constructor() {
    super("A API não respondeu no tempo limite");
    this.name = "RequestTimeoutError";
  }
}

const DEFAULT_TIMEOUT_MS = 10_000;

const TIMEOUTS: readonly [method: string, pathname: RegExp, ms: number][] = [
  ["POST", /^\/api\/v1\/terms\/bulk(\/preview)?$/, 30_000],
  // Acima do pior caso do servidor: duas chamadas de 12 s e 1 s de espera.
  ["POST", /^\/api\/v1\/terms\/suggestions$/, 40_000],
  ["POST", /^\/api\/v1\/terms\/[^/]+\/merge$/, 30_000],
  // Acima do pior caso do servidor: duas avaliações de 15 s, 1 s de espera e 8 s de áudio.
  ["POST", /^\/api\/v1\/practice\/attempts$/, 60_000],
  ["PUT", /^\/api\/v1\/practice\/attempts\/[^/]+\/recording$/, 60_000],
  // Só a pré-carga busca áudio por `fetch`; o `<audio>` não passa por aqui.
  ["GET", /^\/api\/v1\/audio\/[^/]+$/, 20_000],
];

export function timeoutFor(method: string, pathname: string): number {
  const rule = TIMEOUTS.find(([m, path]) => m === method && path.test(pathname));
  return rule?.[2] ?? DEFAULT_TIMEOUT_MS;
}

// Status que não admitem corpo no construtor de `Response`.
const NULL_BODY_STATUSES = [204, 205, 304];

/** `fetch` com limite de tempo que também vale para a leitura do corpo. */
export async function fetchWithTimeout(
  request: Request,
  ms = timeoutFor(request.method, new URL(request.url).pathname),
): Promise<Response> {
  const timeout = AbortSignal.timeout(ms);
  const startedAt = performance.now();
  const report = (kind: RequestFailureKind) => {
    reportRequestFailure({
      kind,
      method: request.method,
      url: request.url,
      waitedMs: performance.now() - startedAt,
    });
  };
  try {
    const response = await globalThis.fetch(request, {
      signal: AbortSignal.any([request.signal, timeout]),
    });
    const body = await response.arrayBuffer();
    if (response.status >= 500) report("http_5xx");
    return new Response(NULL_BODY_STATUSES.includes(response.status) ? null : body, {
      status: response.status,
      statusText: response.statusText,
      headers: response.headers,
    });
  } catch (error) {
    if (request.signal.aborted) throw error;
    report(timeout.aborted ? "timeout" : "network");
    const failure = timeout.aborted ? new RequestTimeoutError() : error;
    ignoreRequestError(failure);
    throw failure;
  }
}
