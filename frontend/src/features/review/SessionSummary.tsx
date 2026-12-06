import { Link } from "@tanstack/react-router";

import type { components } from "@/api/schema";
import { buttonVariants } from "@/components/ui/button";

import { ContinueButton } from "./ContinueButton";

type Summary = components["schemas"]["SessionSummarySchema"];

/** RF-010 e RF-012: o que foi feito hoje e a previsão de amanhã. */
export function SessionSummary({ summary }: { summary: Summary }) {
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Sessão concluída</h1>
      <div className="space-y-1">
        <p>
          {summary.done_reviews} revisões e {summary.done_new} novos hoje
        </p>
        <p className="text-muted-foreground">
          Amanhã: ~{summary.tomorrow_reviews} revisões + até {summary.tomorrow_new} novos
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        {summary.beyond_limit > 0 && <ContinueButton remaining={summary.beyond_limit} />}
        <Link to="/" className={buttonVariants({ variant: "outline", size: "lg" })}>
          Voltar para Revisar
        </Link>
      </div>
    </div>
  );
}
