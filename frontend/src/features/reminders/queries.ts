import type { QueryClient } from "@tanstack/react-query";

import { $api } from "@/api/client";

export const remindersQueryOptions = () => $api.queryOptions("get", "/api/v1/reminders");

/** O registro do aparelho pode ligar os lembretes, que as configurações também mostram. */
export async function refreshReminders(queryClient: QueryClient): Promise<void> {
  await Promise.all(
    [remindersQueryOptions(), $api.queryOptions("get", "/api/v1/settings")].map(({ queryKey }) =>
      queryClient.invalidateQueries({ queryKey }),
    ),
  );
}
