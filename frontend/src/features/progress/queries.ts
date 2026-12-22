import type { QueryClient } from "@tanstack/react-query";

import { $api } from "@/api/client";

export const PROGRESS_KEY = ["get", "/api/v1/progress"] as const;
export const CALENDAR_KEY = ["get", "/api/v1/progress/calendar"] as const;

export const progressQueryOptions = () => $api.queryOptions("get", "/api/v1/progress");

/** `month` no formato `AAAA-MM`. */
export const calendarQueryOptions = (month: string) =>
  $api.queryOptions("get", "/api/v1/progress/calendar", { params: { query: { month } } });

/** Depois de uma nota, do desfazer ou de uma tentativa avaliada. */
export function invalidateProgress(queryClient: QueryClient) {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: PROGRESS_KEY }),
    queryClient.invalidateQueries({ queryKey: CALENDAR_KEY }),
  ]);
}
