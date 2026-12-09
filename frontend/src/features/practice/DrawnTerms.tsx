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
          {sense.definition_en} — {sense.translation_pt}
        </li>
      ))}
    </ul>
  );
}

function TermItem({
  term,
  fixed,
  swapDisabled,
  unavailable,
  onSwap,
}: Omit<DrawnTermsProps, "terms" | "unavailable"> & { term: DrawnTerm; unavailable: boolean }) {
  const [showSenses, setShowSenses] = useState(false);
  const sensesId = `senses-${term.id}`;

  return (
    <li className="space-y-2 rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="mr-auto text-lg font-medium break-words" lang="en">
          {term.text}
        </span>
        <Button
          type="button"
          size="sm"
          variant="ghost"
          aria-expanded={showSenses}
          aria-controls={sensesId}
          aria-label={`Ver significados: ${term.text}`}
          onClick={() => {
            setShowSenses((current) => !current);
          }}
        >
          Ver significados
        </Button>
        {!fixed && (
          <Button
            type="button"
            size="sm"
            variant="outline"
            aria-label={`Trocar: ${term.text}`}
            disabled={swapDisabled}
            onClick={() => {
              onSwap(term.id);
            }}
          >
            Trocar
          </Button>
        )}
      </div>
      {unavailable && (
        <p role="alert" className="text-destructive text-sm">
          O termo <em>{term.text}</em> não está mais disponível. Troque-o para continuar.
        </p>
      )}
      {showSenses && (
        <div id={sensesId}>
          <Senses term={term} />
        </div>
      )}
    </li>
  );
}

/** Termos da rodada, com "Trocar" (RF-004) e "Ver significados" (RF-006, não registrado). */
export function DrawnTerms({ terms, fixed, swapDisabled, unavailable, onSwap }: DrawnTermsProps) {
  return (
    <ul className="space-y-2">
      {terms.map((term) => (
        <TermItem
          key={term.id}
          term={term}
          fixed={fixed}
          swapDisabled={swapDisabled}
          unavailable={unavailable.has(term.id)}
          onSwap={onSwap}
        />
      ))}
    </ul>
  );
}
