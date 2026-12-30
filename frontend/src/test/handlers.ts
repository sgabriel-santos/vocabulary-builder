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
    goal: { done: 0, total: 0, remaining: 0, beyond: 0 },
    answers_today: 0,
    correct_today: 0,
  };
}

export function emptyProgress() {
  return {
    today: "2026-12-22",
    situation: "never" as const,
    current_streak: 0,
    best_streak: 0,
    total_days: 0,
    first_day: null,
    week: [22, 23, 24, 25, 26, 27, 28].map((day) => ({
      date: `2026-12-${String(day)}`,
      studied: false,
    })),
    time_zone: "America/Sao_Paulo",
  };
}

export function defaultSettings() {
  return {
    language: {
      language: "en" as const,
      name: "Inglês",
      cefr_level: "B1" as const,
      new_cards_per_day: 10,
      reviews_per_day: 100,
    },
    interests: null,
    interest_topics: [],
    ai_usage: { block: null, percent: 0 },
    desired_retention: "0.90",
    mastered_stability_days: 60,
    leech_lapses: 5,
    autoplay_term: false,
    autoplay_sentence: false,
    sound_effects: true,
    reminders_enabled: false,
    reminder_time: "19:00",
  };
}

/** Estado padrão: usuário não autenticado, nenhum termo e nenhum cartão. Cada teste sobrescreve o que precisar. */
export const handlers = [
  http.get("/api/v1/auth/me", ({ response }) =>
    response.untyped(apiError(401, "Not authenticated")),
  ),
  // Sem o Google, sem identidade confirmada e com o convite válido.
  http.get("/api/v1/auth/options", ({ response }) => response(200).json({ google: false })),
  http.get("/api/v1/auth/google/pending", ({ response }) =>
    response(404).json({ detail: { code: "google_flow_expired" } }),
  ),
  http.post("/api/v1/auth/google/start", ({ response }) =>
    response(200).json({ authorization_url: "https://accounts.google.com/o/oauth2/v2/auth" }),
  ),
  http.post("/api/v1/auth/google/link", ({ response }) => response(204).empty()),
  http.post("/api/v1/auth/google/signup", ({ response }) => response(204).empty()),
  http.post("/api/v1/invites/check", ({ response }) => response(204).empty()),
  http.post("/api/v1/signup/email-check", ({ response }) => response(204).empty()),
  http.post("/api/v1/signup", ({ response }) => response(204).empty()),
  http.put("/api/v1/settings/interests", ({ response }) => response(204).empty()),
  http.get("/api/v1/terms", ({ response }) =>
    response(200).json({
      items: [],
      total: 0,
      failed_count: 0,
      ai_block: null,
    }),
  ),
  http.get("/api/v1/progress", ({ response }) => response(200).json(emptyProgress())),
  http.get("/api/v1/progress/calendar", ({ request, response }) =>
    response(200).json({
      month: new URL(request.url).searchParams.get("month") ?? "2026-12",
      days: [],
    }),
  ),
  http.get("/api/v1/terms/counts", ({ response }) =>
    response(200).json({
      total: 0,
      new: 0,
      learning: 0,
      review: 0,
      mastered: 0,
      leech: 0,
      suspended: 0,
      processing: 0,
      failed: 0,
      unrecognized: 0,
      merge_pending: 0,
    }),
  ),
  // O menu do desktop consulta a sessão (contagem em "Revisar" e meta).
  http.get("/api/v1/review/session", ({ response }) =>
    response(200).json({ summary: emptySummary(), card: null, upcoming_audio: [] }),
  ),
  // A revisão consulta as configurações (autoplay) e aquece os áudios prontos.
  http.get("/api/v1/settings", ({ response }) => response(200).json(defaultSettings())),
  // Sem chave pública o app esconde os lembretes.
  http.get("/api/v1/reminders", ({ response }) =>
    response(200).json({
      status: "never",
      reminder_time: "19:00",
      offer: null,
      first_word_available: false,
      next_reminder: "today",
      time_zone: "America/Sao_Paulo",
      vapid_public_key: null,
    }),
  ),
  http.put("/api/v1/time-zone", ({ response }) =>
    response(200).json({ time_zone: "America/Sao_Paulo", changed: false }),
  ),
  http.get("/api/v1/languages", ({ response }) =>
    response(200).json({
      active: "en",
      studying: [{ language: "en", name: "Inglês", due_count: 0 }],
      available: [{ language: "ko", name: "Coreano" }],
    }),
  ),
  http.get("/api/v1/audio/{clip_id}", ({ response }) =>
    response.untyped(new HttpResponse(new Uint8Array([0xff, 0xfb]), { status: 200 })),
  ),
  http.post("/api/v1/audio/{clip_id}/retry", ({ params, response }) =>
    response(200).json({ status: "generating", clip_id: params.clip_id }),
  ),
  // Sem termos elegíveis: a prática mostra o estado vazio.
  http.post("/api/v1/practice/draws", ({ response }) =>
    response(200).json({ terms: [], eligible_count: 0 }),
  ),
  http.get("/api/v1/practice/rounds", ({ response }) =>
    response(200).json({ items: [], total: 0 }),
  ),
];
