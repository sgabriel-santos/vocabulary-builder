import { useQuery } from "@tanstack/react-query";

import { languagesQueryOptions } from "@/features/languages/useLanguages";

import { PracticeScreen } from "./PracticeScreen";

/** O sorteio é uma mutation feita no mount: trocar o idioma ativo remonta a tela para sortear de novo. */
export function PracticeRoute() {
  const languages = useQuery(languagesQueryOptions());
  if (languages.isPending) return null;
  return <PracticeScreen key={languages.data?.active} language={languages.data?.active} />;
}
