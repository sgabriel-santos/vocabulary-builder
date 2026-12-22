import { ClockIcon } from "lucide-react";

import type { components } from "@/api/schema";
import { Skeleton } from "@/components/ui/skeleton";

import { MarkedTerm } from "./MarkedTerm";

type TermDetail = components["schemas"]["TermDetailResponse"];

const CARD = "bg-card flex flex-col rounded-xl border px-4.5 py-4";
const LABEL = "text-muted-foreground text-xs font-bold tracking-[0.06em] uppercase";

const PLACEHOLDERS = [
  { title: "Tradução", widths: ["w-[52%]"] },
  { title: "Definição", widths: ["w-[94%]", "w-[70%]"] },
  { title: "Frases de exemplo", widths: ["w-[90%]", "w-[64%]", "w-[84%]", "w-[58%]"] },
];

/** Termo ainda na fila: a frase de contexto e o formato do que vem (FRD §7.2). */
export function TermPreparing({ term }: { term: TermDetail }) {
  const context = term.occurrences.find(
    (occurrence) => occurrence.context_sentence,
  )?.context_sentence;

  return (
    <>
      <div role="status" className="bg-secondary flex items-start gap-2.5 rounded-lg px-3.5 py-3">
        <ClockIcon aria-hidden="true" className="text-primary size-5 shrink-0 stroke-[2.2]" />
        <div className="text-sm leading-[1.45]">
          <p className="font-bold">Preparando este termo</p>
          <p>Leva alguns segundos. Pode sair daqui: ele aparece pronto na lista.</p>
        </div>
      </div>
      {context && (
        <section className={`${CARD} gap-1.5`}>
          <h2 className={LABEL}>Onde você viu</h2>
          <p className="leading-[1.55] break-words">
            <MarkedTerm text={context} forms={[term.text]} />
          </p>
        </section>
      )}
      {PLACEHOLDERS.map(({ title, widths }) => (
        <section key={title} aria-label={`${title}: em preparo`} className={`${CARD} gap-3`}>
          <h2 className={LABEL}>{title}</h2>
          {widths.map((width) => (
            <Skeleton key={width} aria-hidden="true" className={`h-3.5 ${width}`} />
          ))}
        </section>
      ))}
    </>
  );
}
