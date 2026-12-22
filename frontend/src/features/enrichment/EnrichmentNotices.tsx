import { useQuery } from "@tanstack/react-query";
import type { components } from "@/api/schema";
import { Notice } from "@/components/feedback/Notice";
import { languageName } from "@/features/languages/languages";
import { languagesQueryOptions } from "@/features/languages/useLanguages";

import { ReprocessButton } from "./ReprocessButton";

type TermDetail = components["schemas"]["TermDetailResponse"];

// Aproximação da normalização do backend: basta para não exibir "Forma base" igual ao texto.
function sameText(a: string, b: string): boolean {
  const normalize = (s: string) => s.trim().replace(/\s+/g, " ").toLowerCase();
  return normalize(a) === normalize(b);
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
        <Notice
          tone="danger"
          title="Não foi possível enriquecer este termo. Tente reprocessar."
          action={<ReprocessButton term={term} />}
        />
      )}
      {/* Sem enriquecimento, o detalhe já mostra o painel próprio. */}
      {term.status === "unrecognized" && term.enrichment !== null && (
        <Notice
          tone="warning"
          title={`Não reconhecemos “${term.text}” em ${languageName(term.language, languages).toLowerCase()}`}
          description="Se foi erro de digitação, corrija o texto. Se for de outro idioma, troque o idioma ativo e adicione de novo."
        />
      )}
      {term.new_context_pending && (
        <Notice tone="info" title="Há contexto novo. Reprocessar substituirá suas edições." />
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
