import type { QueryClient } from "@tanstack/react-query";

import { $api } from "@/api/client";

export const remindersQueryOptions = () => $api.queryOptions("get", "/api/v1/reminders");

export const DEVICE_STATUS_KEY = ["reminders", "device"] as const;

/** O registro do aparelho pode ligar os lembretes, que as configurações também mostram. */
export async function refreshReminders(queryClient: QueryClient): Promise<void> {
  await Promise.all(
    [
      DEVICE_STATUS_KEY,
      remindersQueryOptions().queryKey,
      $api.queryOptions("get", "/api/v1/settings").queryKey,
    ].map((queryKey) => queryClient.invalidateQueries({ queryKey })),
  );
}
