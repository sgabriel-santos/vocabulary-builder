import { useQueryClient } from "@tanstack/react-query";
import { useLocation, useNavigate } from "@tanstack/react-router";

import { $api } from "@/api/client";

export const languagesQueryOptions = () => $api.queryOptions("get", "/api/v1/languages");

const LANGUAGES_KEY = languagesQueryOptions().queryKey;

/** Rotas de um item de outro idioma: ao trocar, voltam para a lista. */
function isItemRoute(pathname: string): boolean {
  return pathname.startsWith("/terms/") || pathname.startsWith("/practice/rounds/");
}

/** Depois de trocar o idioma ativo, tudo o que estava em cache pertence ao idioma anterior. */
function useAfterLanguageChange() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const pathname = useLocation({ select: (location) => location.pathname });

  return async (languages: unknown) => {
    queryClient.setQueryData(LANGUAGES_KEY, languages);
    if (isItemRoute(pathname)) await navigate({ to: "/terms" });
    await queryClient.invalidateQueries({
      predicate: (query) => query.queryKey[1] !== "/api/v1/auth/me",
    });
  };
}

export function useSwitchLanguage() {
  const afterChange = useAfterLanguageChange();
  return $api.useMutation("put", "/api/v1/languages/active", { onSuccess: afterChange });
}

export function useAddLanguage() {
  const afterChange = useAfterLanguageChange();
  return $api.useMutation("post", "/api/v1/languages", { onSuccess: afterChange });
}
