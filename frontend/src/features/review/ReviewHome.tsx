import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { Button, buttonVariants } from "@/components/ui/button";

import { ContinueButton } from "./ContinueButton";
import { reviewSessionQueryOptions } from "./session-query";

/** Tela inicial (RF-004): o que há para hoje, ou a previsão de amanhã. */
export function ReviewHome() {
  const session = useQuery(reviewSessionQueryOptions());

  let body;
  if (session.isPending) {
    body = <p className="text-muted-foreground">Carregando…</p>;
  } else if (session.isError) {
    body = (
      <div role="alert" className="space-y-2">
        <p className="text-destructive">Não foi possível carregar a revisão.</p>
        <Button
          variant="outline"
          size="sm"
          onClick={() => {
            void session.refetch();
          }}
        >
          Tentar novamente
        </Button>
      </div>
    );
  } else {
    const { summary, card } = session.data;
    if (!summary.has_any_card) {
      body = (
        <div className="space-y-3">
          <p>Nenhum cartão ainda. Os termos viram cartões quando o enriquecimento termina.</p>
          <Link to="/capture" className={buttonVariants({ variant: "outline" })}>
            Capturar termo
          </Link>
        </div>
      );
    } else if (!card && summary.beyond_limit > 0) {
      // Limite de revisões atingido com vencidas sobrando: "Tudo em dia" seria falso.
      body = (
        <div className="space-y-4">
          <div className="space-y-1">
            <p className="text-lg">Limite de revisões de hoje atingido.</p>
            <p className="text-muted-foreground text-sm">
              Amanhã: ~{summary.tomorrow_reviews + summary.tomorrow_new} cartões.
            </p>
          </div>
          <ContinueButton remaining={summary.beyond_limit} />
        </div>
      );
    } else if (!card) {
      const tomorrow = summary.tomorrow_reviews + summary.tomorrow_new;
      body = <p>Tudo em dia. Amanhã: ~{tomorrow} cartões.</p>;
    } else {
      body = (
        <div className="space-y-4">
          <div className="space-y-1">
            <p className="text-lg">
              {summary.total} para hoje · {summary.new} novos
            </p>
            {summary.beyond_limit > 0 && (
              <p className="text-muted-foreground text-sm">
                +{summary.beyond_limit} além do limite
              </p>
            )}
          </div>
          <Link to="/review" className={buttonVariants({ size: "lg" })}>
            Começar
          </Link>
        </div>
      );
    }
  }

  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">Revisar</h1>
      {body}
    </section>
  );
}
