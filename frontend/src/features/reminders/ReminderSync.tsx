import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

import { meQueryOptions } from "@/api/client";

import { closeReminderNotifications, syncDevice } from "./device";
import { DEVICE_STATUS_KEY, refreshReminders, remindersQueryOptions } from "./queries";

/** Mantém o registro deste aparelho em dia; falha em silêncio e repete na próxima abertura. */
export function ReminderSync() {
  const queryClient = useQueryClient();
  const { data: user } = useQuery({ ...meQueryOptions(), staleTime: "static" });
  const userId = user?.id;

  useEffect(() => {
    const close = () => {
      if (document.visibilityState !== "visible") return;
      closeReminderNotifications().catch(() => undefined);
    };
    close();
    document.addEventListener("visibilitychange", close);
    return () => {
      document.removeEventListener("visibilitychange", close);
    };
  }, []);

  useEffect(() => {
    if (!userId) return;
    const getPublicKey = async () =>
      (await queryClient.query({ ...remindersQueryOptions(), staleTime: 0 })).vapid_public_key;
    const sync = () => {
      syncDevice(userId, getPublicKey)
        .then((activated) => (activated ? refreshReminders(queryClient) : undefined))
        .catch(() => undefined)
        // A permissão ou o registro podem ter mudado a situação mostrada na tela.
        .finally(() => void queryClient.invalidateQueries({ queryKey: DEVICE_STATUS_KEY }));
    };
    sync();

    let status: PermissionStatus | undefined;
    let disposed = false;
    if ("permissions" in navigator) {
      navigator.permissions
        .query({ name: "notifications" })
        .then((result) => {
          if (disposed) return;
          status = result;
          status.addEventListener("change", sync);
        })
        .catch(() => undefined);
    }
    return () => {
      disposed = true;
      status?.removeEventListener("change", sync);
    };
  }, [userId, queryClient]);

  return null;
}
