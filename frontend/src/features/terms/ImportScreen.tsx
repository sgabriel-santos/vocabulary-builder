import { useQuery } from "@tanstack/react-query";

import { PageHeader } from "@/components/layout/PageHeader";
import { languageName } from "@/features/languages/languages";
import { languagesQueryOptions } from "@/features/languages/useLanguages";
import { useIsDesktop } from "@/lib/useIsDesktop";

import { BulkImport } from "./BulkImport";

/** Importação no desktop; no celular a rota leva à aba "Lista" da captura. */
export function ImportScreen() {
  const isDesktop = useIsDesktop();
  const languages = useQuery(languagesQueryOptions()).data;

  return (
    <section className="flex flex-col gap-4">
      {isDesktop ? (
        <div className="flex flex-col gap-1">
          <h1 className="font-heading text-[1.75rem] font-bold">Importar lista</h1>
          <p className="text-muted-foreground">
            Cole os termos, confira a prévia ao lado e importe.
            {languages &&
              ` Vão para o seu vocabulário de ${languageName(languages.active, languages).toLowerCase()}.`}
          </p>
        </div>
      ) : (
        <PageHeader title="Importar lista" backTo="/terms" />
      )}
      <BulkImport />
    </section>
  );
}
