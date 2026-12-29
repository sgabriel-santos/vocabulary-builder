import { Link } from "@tanstack/react-router";

import { $api } from "@/api/client";
import type { components } from "@/api/schema";
import { ErrorState } from "@/components/feedback/ErrorState";
import { DetailSkeleton } from "@/components/feedback/skeletons";
import { buttonVariants } from "@/components/ui/button";
import type { AiBlock } from "@/features/ai-usage/limit-messages";
import { AudioButton } from "@/features/audio/AudioButton";
import { FREQUENCY_LABELS, REGISTER_LABELS, TERM_TYPE_LABELS } from "@/features/enrichment/labels";
import { isProcessing, POLL_INTERVAL_MS } from "@/features/enrichment/polling";
import { formatDue } from "@/features/review/format-due";
import { MASTERY_LABELS, SUSPENDED_LABEL } from "@/features/review/labels";
import { StrengthBars } from "@/features/review/StrengthBars";

import { MarkedTerm } from "./MarkedTerm";
import { readyText } from "./secondary-text";

type Detail = components["schemas"]["TermDetailResponse"];

function reviewText({ suspended, due_in_days }: NonNullable<Detail["review"]>): string {
  if (suspended || due_in_days === null) return "";
  const due = formatDue(due_in_days, false);
  return due_in_days < 0 ? ` · ${due}` : ` · próxima ${due}`;
}

function statusText(status: Detail["status"], block: AiBlock | null | undefined): string | null {
  if (status === "pending") return `Na fila. ${readyText(block)}.`;
  if (status === "enriching") return `Preparando… ${readyText(null)}.`;
  if (status === "failed") return "Não foi possível preparar.";
  if (status === "unrecognized") return "Não reconhecido. Confira a grafia.";
  return null;
}

function PreviewBody({ term, block }: { term: Detail; block: AiBlock | null | undefined }) {
  const payload = term.enrichment?.payload;
  const [sense] = payload?.senses ?? [];
  const example =
    term.occurrences.find((occurrence) => occurrence.context_sentence)?.context_sentence ??
    term.sentences[0]?.text;
  const status = statusText(term.status, block);

  return (
    <>
      <div className="flex items-center gap-2.5">
        <h2 className="font-heading min-w-0 text-3xl font-bold break-words">{term.text}</h2>
        <AudioButton audio={term.audio} label={term.text} variant="term" className="lg:size-10" />
      </div>
      {payload && (
        <>
          <p className="flex flex-wrap items-baseline gap-x-2.5">
            <span className="font-heading text-primary text-lg font-bold">
              {sense?.translation_pt}
            </span>
            {payload.pronunciation && (
              <span className="font-ipa text-muted-foreground">{payload.pronunciation}</span>
            )}
          </p>
          <ul className="flex flex-wrap gap-1.5">
            {[
              TERM_TYPE_LABELS[payload.term_type],
              payload.cefr_level,
              REGISTER_LABELS[payload.register],
              FREQUENCY_LABELS[payload.frequency],
            ].map((label) => (
              <li key={label} className="bg-muted rounded-full px-2 py-0.5 text-xs font-bold">
                {label}
              </li>
            ))}
          </ul>
        </>
      )}
      {status && <p className="text-muted-foreground text-sm">{status}</p>}
      {term.review && (
        <div className="bg-background flex items-center gap-2.5 rounded-[0.75rem] px-3 py-2.5">
          <StrengthBars strength={term.review.strength} />
          <p className="text-sm">
            <b>{term.review.suspended ? SUSPENDED_LABEL : MASTERY_LABELS[term.review.mastery]}</b>
            <span className="text-muted-foreground">{reviewText(term.review)}</span>
          </p>
        </div>
      )}
      {sense && (
        <div className="flex flex-col gap-1">
          <h3 className="text-muted-foreground text-xs font-bold tracking-[0.05em] uppercase">
            Sentido 1 · {sense.part_of_speech}
          </h3>
          <p className="text-[0.9375rem] leading-normal">{sense.display_definition}</p>
        </div>
      )}
      {example && (
        <p className="text-sm leading-normal italic">
          <MarkedTerm
            text={example}
            forms={[term.text, payload?.canonical_form ?? "", ...(payload?.inflections ?? [])]}
          />
        </p>
      )}
    </>
  );
}

/** Painel lateral do desktop largo: o mesmo dado do detalhe, resumido. */
export function TermPreview({
  termId,
  block,
}: {
  termId: string;
  block?: AiBlock | null | undefined;
}) {
  const query = $api.useQuery(
    "get",
    "/api/v1/terms/{term_id}",
    { params: { path: { term_id: termId } } },
    {
      refetchInterval: (current) =>
        current.state.data && isProcessing(current.state.data.status) ? POLL_INTERVAL_MS : false,
    },
  );

  return (
    <aside
      aria-label="Termo selecionado"
      className="bg-card sticky top-0 flex h-dvh w-75 shrink-0 flex-col gap-3.5 overflow-y-auto border-l px-5 py-6 2xl:w-90"
    >
      {query.isPending && <DetailSkeleton />}
      {query.isError && !query.data && (
        <ErrorState
          what="o termo"
          onRetry={() => {
            void query.refetch();
          }}
        />
      )}
      {query.data && <PreviewBody term={query.data} block={block} />}
      <Link
        to="/terms/$termId"
        params={{ termId }}
        className={buttonVariants({
          variant: "outline",
          className: "font-heading mt-auto h-11 shrink-0 border-2 text-[0.9375rem]",
        })}
      >
        Abrir termo completo
      </Link>
    </aside>
  );
}
