import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "@tanstack/react-router";
import { useEffect } from "react";

import { fetchClient, meQueryOptions } from "@/api/client";
import { languagesQueryOptions } from "@/features/languages/useLanguages";
import { TERM_DETAILS_KEY } from "@/features/practice/useSubmitAttempt";
import { CALENDAR_KEY, PROGRESS_KEY } from "@/features/progress/queries";
import { isPhoneOrTablet } from "@/features/reminders/device";
import { remindersQueryOptions } from "@/features/reminders/queries";
import { SESSION_KEY } from "@/features/review/session-query";
import { LIST_KEY } from "@/features/terms/useTermMutations";

/** Informa o fuso do aparelho; falha em silêncio e repete na próxima abertura. */
export function TimeZoneSync() {
  const queryClient = useQueryClient();
  const router = useRouter();
  const { data: user } = useQuery({ ...meQueryOptions(), staleTime: "static" });
  const userId = user?.id;

  useEffect(() => {
    if (!userId) return;
    const abort = new AbortController();
    let sending = false;
    let last: string | null = null;

    const refreshDay = () => {
      for (const queryKey of [
        PROGRESS_KEY,
        CALENDAR_KEY,
        LIST_KEY,
        TERM_DETAILS_KEY,
        remindersQueryOptions().queryKey,
        languagesQueryOptions().queryKey,
      ]) {
        void queryClient.invalidateQueries({ queryKey });
      }
      // Buscar a sessão no meio da revisão poderia trocar o cartão na tela: a próxima nota já
      // devolve a sessão no fuso novo.
      const reviewing = router.state.location.pathname === "/review";
      void queryClient.invalidateQueries({
        queryKey: SESSION_KEY,
        ...(reviewing && { refetchType: "none" }),
      });
    };

    const report = async () => {
      if (sending || document.visibilityState !== "visible") return;
      const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
      if (!zone) return;
      sending = true;
      try {
        const { data } = await fetchClient.PUT("/api/v1/time-zone", {
          body: { time_zone: zone, device: isPhoneOrTablet() ? "phone" : "computer" },
          signal: abort.signal,
        });
        if (!data || abort.signal.aborted) return;
        // Sem `changed`, a diferença para a resposta anterior é troca feita por outro aparelho.
        if (data.changed || (last !== null && last !== data.time_zone)) refreshDay();
        last = data.time_zone;
      } catch {
        // A próxima abertura tenta de novo.
      } finally {
        sending = false;
      }
    };

    const onVisibilityChange = () => void report();
    onVisibilityChange();
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      abort.abort();
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [userId, queryClient, router]);

  return null;
}
