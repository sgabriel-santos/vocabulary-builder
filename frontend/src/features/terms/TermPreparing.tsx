import { ClockIcon } from "lucide-react";

import type { components } from "@/api/schema";
import { Notice } from "@/components/feedback/Notice";
import { Skeleton } from "@/components/ui/skeleton";
import { LIMIT_DESCRIPTIONS, LIMIT_TITLES } from "@/features/ai-usage/limit-messages";
import { UsageLink } from "@/features/ai-usage/UsageLink";
import { cn } from "@/lib/utils";

import { MarkedTerm } from "./MarkedTerm";

type TermDetail = components["schemas"]["TermDetailResponse"];

const CARD = "bg-card flex flex-col rounded-xl border px-4.5 py-4";
const LABEL = "text-muted-foreground text-xs font-bold tracking-[0.06em] uppercase";

interface PlaceholderProps {
  title: string;
  widths: string[];
  still: boolean;
}

function Placeholder({ title, widths, still }: PlaceholderProps) {
  return (
    <section aria-label={`${title}: em preparo`} className={`${CARD} gap-3`}>
      <h2 className={LABEL}>{title}</h2>
      {widths.map((width) => (
        <Skeleton
          key={width}
          aria-hidden="true"
          className={cn("h-3.5", width, still && "animate-none")}
        />
      ))}
    </section>
  );
}

/** Termo ainda na fila: a frase de contexto e o formato do que vem (FRD §7.2). */
export function TermPreparing({ term }: { term: TermDetail }) {
  const context = term.occurrences.find(
    (occurrence) => occurrence.context_sentence,
  )?.context_sentence;

  const block = term.ai_block;
  // Nada está sendo gerado com a IA bloqueada: os espaços ficam parados.
  const still = block !== null;

  return (
    <>
      {block ? (
        <Notice
          tone="warning"
          title={LIMIT_TITLES[block]}
          description={LIMIT_DESCRIPTIONS.term[block]}
          action={block === "daily_limit" ? <UsageLink /> : undefined}
        />
      ) : (
        <div role="status" className="bg-secondary flex items-start gap-2.5 rounded-lg px-3.5 py-3">
          <ClockIcon aria-hidden="true" className="text-primary size-5 shrink-0 stroke-[2.2]" />
          <div className="text-sm leading-[1.45]">
            <p className="font-bold">Preparando este termo</p>
            <p>Leva alguns segundos. Pode sair daqui: ele aparece pronto na lista.</p>
          </div>
        </div>
      )}
      {/* No desktop são duas colunas, com a frase por último; no celular ela vem primeiro. */}
      <div className="flex flex-col gap-3.5 lg:flex-row lg:items-start lg:gap-6">
        <div className="contents lg:flex lg:min-w-0 lg:flex-[1_1_23.75rem] lg:flex-col lg:gap-4">
          <Placeholder title="Tradução" still={still} widths={["w-[52%]"]} />
          <Placeholder title="Definição" still={still} widths={["w-[94%]", "w-[70%]"]} />
          {context && (
            <section className={`${CARD} order-first gap-1.5 lg:order-last`}>
              <h2 className={LABEL}>Onde você viu</h2>
              <p className="leading-[1.55] break-words">
                <MarkedTerm text={context} forms={[term.text]} />
              </p>
            </section>
          )}
        </div>
        <div className="lg:min-w-0 lg:flex-[1_1_21.25rem]">
          <Placeholder
            title="Frases de exemplo"
            still={still}
            widths={["w-[90%]", "w-[64%]", "w-[84%]", "w-[58%]"]}
          />
        </div>
      </div>
    </>
  );
}
