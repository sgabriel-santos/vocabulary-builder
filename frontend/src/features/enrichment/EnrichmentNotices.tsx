import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";

import type { components } from "@/api/schema";
import { languageName } from "@/features/languages/languages";
import { languagesQueryOptions } from "@/features/languages/useLanguages";
import { cn } from "@/lib/utils";

type TermDetail = components["schemas"]["TermDetailResponse"];

// Aproximação da normalização do backend: basta para não exibir "Forma base" igual ao texto.
function sameText(a: string, b: string): boolean {
  const normalize = (s: string) => s.trim().replace(/\s+/g, " ").toLowerCase();
  return normalize(a) === normalize(b);
}

function Notice({ children, tone = "info" }: { children: ReactNode; tone?: "info" | "error" }) {
  return (
    <p
      className={cn(
        "rounded-md px-3 py-2 text-sm break-words",
        tone === "error" ? "bg-destructive/10 text-destructive" : "bg-muted",
      )}
    >
      {children}
    </p>
  );
}

/** Avisos do detalhe (FRD §7 e blueprint §2.8.4); cada um só na sua condição. */
export function EnrichmentNotices({ term }: { term: TermDetail }) {
  const { data: languages } = useQuery(languagesQueryOptions());
  const canonical = term.enrichment?.canonical_form;
  const showBaseForm =
    term.text_confirmed && canonical !== undefined && !sameText(canonical, term.text);

  return (
    <>
      {term.status === "failed" && (
        <Notice tone="error">Não foi possível enriquecer este termo. Tente reprocessar.</Notice>
      )}
      {term.status === "unrecognized" && (
        <Notice tone="error">
          Não reconhecemos <em>{term.text}</em> como um termo em{" "}
          {languageName(term.language, languages).toLowerCase()}. Se ele for de outro idioma, troque
          o idioma ativo e capture de novo; depois exclua este termo.
        </Notice>
      )}
      {term.new_context_pending && (
        <Notice>Há contexto novo. Reprocessar substituirá suas edições.</Notice>
      )}
      {term.spelling_corrected_from && (
        <p className="text-muted-foreground text-sm break-words">
          Corrigido de <em>{term.spelling_corrected_from}</em>
        </p>
      )}
      {showBaseForm && (
        <p className="text-muted-foreground text-sm break-words">
          Forma base: <em>{canonical}</em>
        </p>
      )}
    </>
  );
}
