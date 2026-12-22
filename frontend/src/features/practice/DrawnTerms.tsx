import { EyeIcon, RefreshCwIcon } from "lucide-react";
import { useState } from "react";

import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";

type DrawnTerm = components["schemas"]["DrawnTermOut"];

interface DrawnTermsProps {
  terms: DrawnTerm[];
  /** Depois do 1º envio avaliado os termos ficam fixos e "Trocar" some (RN-008). */
  fixed: boolean;
  /** "Trocar" desativado: não há outro termo elegível fora da rodada (RF-004). */
  swapDisabled: boolean;
  /** Termos recusados no envio (excluídos ou suspensos desde o sorteio). */
  unavailable: ReadonlySet<string>;
  onSwap: (termId: string) => void;
  language?: components["schemas"]["Language"];
}

function Senses({ term }: { term: DrawnTerm }) {
  if (term.senses.length === 0) {
    return <p className="text-muted-foreground text-sm">Este termo ainda não tem significados</p>;
  }
  return (
    <ul className="space-y-1 text-sm">
      {term.senses.map((sense, index) => (
        <li key={index} className="break-words">
          <span className="text-muted-foreground italic">{sense.part_of_speech}</span>{" "}
          {sense.definition} — {sense.translation_pt}
        </li>
      ))}
    </ul>
  );
}

const ICON_CLASS = "text-muted-foreground size-5 lg:size-5.5";

function TermItem({
  term,
  fixed,
  swapDisabled,
  unavailable,
  onSwap,
  language,
}: Omit<DrawnTermsProps, "terms" | "unavailable"> & { term: DrawnTerm; unavailable: boolean }) {
  const [showSenses, setShowSenses] = useState(false);
  const sensesId = `senses-${term.id}`;

  return (
    <li className="bg-card rounded-[0.875rem] border py-2.5 pr-2 pl-3.5 lg:py-3 lg:pr-2.5 lg:pl-4.5">
      <div className="flex items-center gap-1">
        <span className="min-w-0 flex-1 text-lg font-bold break-words lg:text-xl" lang={language}>
          {term.text}
        </span>
        <Button
          type="button"
          size="icon"
          variant="ghost"
          aria-expanded={showSenses}
          aria-controls={sensesId}
          aria-label={`Ver significados: ${term.text}`}
          title="Ver significados"
          onClick={() => {
            setShowSenses((current) => !current);
          }}
        >
          <EyeIcon aria-hidden="true" className={ICON_CLASS} />
        </Button>
        {!fixed && (
          <Button
            type="button"
            size="icon"
            variant="ghost"
            aria-label={`Trocar: ${term.text}`}
            title="Trocar"
            disabled={swapDisabled}
            onClick={() => {
              onSwap(term.id);
            }}
          >
            <RefreshCwIcon aria-hidden="true" className={ICON_CLASS} />
          </Button>
        )}
      </div>
      {unavailable && (
        <p role="alert" className="text-danger-text pt-1 pr-1.5 text-sm">
          O termo <em>{term.text}</em> não está mais disponível. Troque-o para continuar.
        </p>
      )}
      {showSenses && (
        <div id={sensesId} className="pt-1 pr-1.5">
          <Senses term={term} />
        </div>
      )}
    </li>
  );
}

/** Termos da rodada, com "Trocar" (RF-004) e "Ver significados" (RF-006, não registrado). */
export function DrawnTerms({
  terms,
  fixed,
  swapDisabled,
  unavailable,
  onSwap,
  language,
}: DrawnTermsProps) {
  return (
    <ul className="flex flex-col gap-2 lg:gap-2.5">
      {terms.map((term) => (
        <TermItem
          key={term.id}
          term={term}
          fixed={fixed}
          swapDisabled={swapDisabled}
          unavailable={unavailable.has(term.id)}
          onSwap={onSwap}
          language={language}
        />
      ))}
    </ul>
  );
}
