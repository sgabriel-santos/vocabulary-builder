import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { PageHeader } from "@/components/layout/PageHeader";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Flag } from "@/features/languages/Flag";
import { languageName } from "@/features/languages/languages";
import { languagesQueryOptions } from "@/features/languages/useLanguages";
import { useIsDesktop } from "@/lib/useIsDesktop";

import { BulkImport } from "./BulkImport";
import { CaptureForm } from "./CaptureForm";

export type CaptureTab = "one" | "list";

const TAB_CLASS = "data-active:bg-card h-10 min-h-10 rounded-[10px] text-[0.9375rem] font-bold";

/** Captura (RF-018): no celular, "Um termo" e "Lista" em abas; no desktop, só um termo. */
export function CaptureScreen({
  initialTerm,
  tab,
  onTabChange,
}: {
  initialTerm?: string;
  tab: CaptureTab;
  onTabChange: (tab: CaptureTab) => void;
}) {
  const isDesktop = useIsDesktop();
  const languages = useQuery(languagesQueryOptions()).data;
  const language = languages && languageName(languages.active, languages);

  return (
    <section className="flex flex-col gap-4">
      {isDesktop ? (
        <div className="flex flex-col gap-1">
          <h1 className="font-heading text-[1.75rem] font-bold">Adicionar termo</h1>
          <p className="text-muted-foreground">
            {language && (
              <>
                Vai para o seu vocabulário de{" "}
                <Flag
                  language={languages.active}
                  className="mx-0.5 inline-block h-3.5 w-5.25 align-[-2px]"
                />{" "}
                {language.toLowerCase()}.{" "}
              </>
            )}
            Tem vários?{" "}
            <Link to="/import" className="text-primary font-semibold underline underline-offset-2">
              Importe uma lista
            </Link>
            .
          </p>
        </div>
      ) : (
        <PageHeader
          title="Adicionar"
          backTo="/"
          close
          actions={
            language && (
              <span className="text-muted-foreground flex items-center gap-1.5 text-[0.8125rem]">
                <Flag language={languages.active} className="h-3.5 w-5.25" />
                {language}
              </span>
            )
          }
        />
      )}
      {/* Os dois painéis ficam montados: trocar de aba não apaga o texto. */}
      <Tabs
        className="gap-4"
        value={isDesktop ? "one" : tab}
        onValueChange={(value) => {
          onTabChange(value as CaptureTab);
        }}
      >
        {!isDesktop && (
          <TabsList className="grid w-full grid-cols-2 rounded-lg p-1">
            <TabsTrigger value="one" className={TAB_CLASS}>
              Um termo
            </TabsTrigger>
            <TabsTrigger value="list" className={TAB_CLASS}>
              Lista
            </TabsTrigger>
          </TabsList>
        )}
        <TabsContent value="one" keepMounted className="text-base">
          <CaptureForm initialTerm={initialTerm} />
        </TabsContent>
        {!isDesktop && (
          <TabsContent value="list" keepMounted className="text-base">
            <BulkImport />
          </TabsContent>
        )}
      </Tabs>
    </section>
  );
}
