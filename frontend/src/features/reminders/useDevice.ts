import { useQuery, useQueryClient } from "@tanstack/react-query";

import { meQueryOptions } from "@/api/client";

import { activateDevice, deviceStatus, type ActivationResult } from "./device";
import { DEVICE_STATUS_KEY, refreshReminders } from "./queries";

/** Situação deste aparelho e a ativação dele. `status` fica `undefined` enquanto carrega. */
export function useDevice() {
  const queryClient = useQueryClient();
  const userId = useQuery({ ...meQueryOptions(), staleTime: "static" }).data?.id;
  const { data: status } = useQuery({
    queryKey: [...DEVICE_STATUS_KEY, userId],
    queryFn: () => deviceStatus(userId ?? ""),
    enabled: userId !== undefined,
    staleTime: 0,
    // A permissão pode mudar nas configurações do Android, fora do app.
    refetchOnWindowFocus: "always",
  });

  /** Chamar direto no toque, sem `await` antes. */
  function activate(publicKey: string): Promise<ActivationResult> {
    if (userId === undefined) return Promise.resolve("failed");
    return activateDevice(userId, publicKey).then(async (result) => {
      await refreshReminders(queryClient);
      return result;
    });
  }

  return { status, activate };
}
