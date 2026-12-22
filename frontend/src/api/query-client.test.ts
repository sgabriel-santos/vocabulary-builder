import { MutationObserver, onlineManager } from "@tanstack/react-query";

import { queryClient } from "./query-client";

afterEach(() => {
  onlineManager.setOnline(true);
  queryClient.clear();
});

it("sem rede, a mutação falha em vez de ficar pausada", async () => {
  onlineManager.setOnline(false);
  const mutation = new MutationObserver(queryClient, {
    mutationFn: () => Promise.reject(new TypeError("Failed to fetch")),
  });

  await expect(mutation.mutate()).rejects.toThrow("Failed to fetch");
});
