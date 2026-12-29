import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";

import { $api } from "@/api/client";
import { unsubscribeOnLogout } from "@/features/reminders/device";
import { setMonitoringUser } from "@/lib/monitoring";

export function useLogout() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  return $api.useMutation("post", "/api/v1/auth/logout", {
    // Mesmo se a chamada falhar, o estado local do usuário é descartado.
    onSettled: async () => {
      await unsubscribeOnLogout();
      queryClient.clear();
      setMonitoringUser(null);
      void navigate({ to: "/login" });
    },
  });
}
