import { HttpResponse } from "msw";
import { createOpenApiHttp } from "openapi-msw";

import type { paths } from "@/api/schema";

export const http = createOpenApiHttp<paths>({ baseUrl: "http://localhost:5173" });

/** Erro no formato padrão do FastAPI (o corpo de 401/429 não está no OpenAPI). */
export function apiError(status: number, detail: string) {
  return HttpResponse.json({ detail }, { status });
}

export function emptySummary() {
  return {
    total: 0,
    reviews: 0,
    new: 0,
    beyond_limit: 0,
    done_reviews: 0,
    done_new: 0,
    tomorrow_reviews: 0,
    tomorrow_new: 0,
    has_any_card: false,
  };
}

/** Estado padrão: API saudável, usuário não autenticado, nenhum termo e nenhum cartão. Cada teste sobrescreve o que precisar. */
export const handlers = [
  http.get("/api/v1/health", ({ response }) =>
    response(200).json({ status: "ok", database: "ok" }),
  ),
  http.get("/api/v1/auth/me", ({ response }) =>
    response.untyped(apiError(401, "Not authenticated")),
  ),
  http.get("/api/v1/terms", ({ response }) =>
    response(200).json({ items: [], total: 0, failed_count: 0, daily_limit_reached: false }),
  ),
  // O AppShell consulta a sessão em toda tela ("Revisar · N").
  http.get("/api/v1/review/session", ({ response }) =>
    response(200).json({ summary: emptySummary(), card: null, upcoming_audio: [] }),
  ),
  http.post("/api/v1/audio/{clip_id}/retry", ({ params, response }) =>
    response(200).json({ status: "generating", clip_id: params.clip_id }),
  ),
];
