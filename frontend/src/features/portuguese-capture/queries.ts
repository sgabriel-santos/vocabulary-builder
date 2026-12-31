import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { toast } from "sonner";

import { $api } from "@/api/client";
import { type LanguagesOut, savedInNotice } from "@/features/languages/languages";
import { languagesQueryOptions } from "@/features/languages/useLanguages";
import { errorMessage } from "@/features/terms/error-messages";
import { invalidateTerms } from "@/features/terms/useTermMutations";

const TOAST_DURATION_MS = 6_000;

export function useSuggestTerm() {
  return $api.useMutation("post", "/api/v1/terms/suggestions");
}

/** Os avisos ficam aqui, e não na tela: valem mesmo se a pessoa sair durante o salvamento. */
export function useSaveSuggestion() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  return $api.useMutation("post", "/api/v1/terms/from-portuguese", {
    onSuccess: (data) => {
      const action = {
        label: "Ver termo",
        onClick: () => {
          void navigate({ to: "/terms/$termId", params: { termId: data.term.id } });
        },
      };
      const options = { action, duration: TOAST_DURATION_MS };
      const languagesKey = languagesQueryOptions().queryKey;
      const languages = queryClient.getQueryData<LanguagesOut>(languagesKey);
      const notice = savedInNotice(
        data.language,
        languages && { ...languages, active: data.active_language },
      );
      if (notice) {
        toast.info(notice);
        void queryClient.invalidateQueries({ queryKey: languagesKey });
      }
      if (data.created) toast.success(`${data.term.text} salvo`, options);
      else toast.info(`Você já tinha o termo ${data.term.text}`, options);
      void invalidateTerms(queryClient);
    },
    onError: (error) => {
      toast.error(errorMessage(error));
    },
  });
}
