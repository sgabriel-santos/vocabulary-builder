import { useState } from "react";
import { toast } from "sonner";

import type { components } from "@/api/schema";
import { ConfirmDialog } from "@/features/terms/ConfirmDialog";
import { errorMessage } from "@/features/terms/error-messages";

import { useReprocessTerm } from "./useEnrichmentMutations";

type TermDetail = components["schemas"]["TermDetailResponse"];

const REPROCESSABLE: ReadonlySet<TermDetail["status"]> = new Set([
  "ready",
  "failed",
  "unrecognized",
]);

/** RF-004: com edições manuais, confirma antes de substituí-las. */
export function useReprocess(term: TermDetail) {
  const [confirming, setConfirming] = useState(false);
  const reprocess = useReprocessTerm(term.id);

  function run() {
    reprocess.mutate(
      { params: { path: { term_id: term.id } } },
      {
        onSuccess: () => {
          setConfirming(false);
        },
        onError: (error) => {
          setConfirming(false);
          toast.error(errorMessage(error));
        },
      },
    );
  }

  return {
    available: REPROCESSABLE.has(term.status),
    pending: reprocess.isPending,
    start: () => {
      if (term.enrichment?.edited_by_user) setConfirming(true);
      else run();
    },
    dialog: (
      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title={`Reprocessar substituirá suas edições em ${term.text}. Continuar?`}
        confirmLabel="Reprocessar"
        confirmVariant="default"
        pending={reprocess.isPending}
        onConfirm={run}
      />
    ),
  };
}
