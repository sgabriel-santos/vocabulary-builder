import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { toast } from "sonner";

import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { ConfirmDialog } from "@/features/terms/ConfirmDialog";
import { errorMessage, extractApiError } from "@/features/terms/error-messages";
import { useRefreshTerm } from "@/features/terms/useTermMutations";

import { useDismissMerge, useMergeTerm } from "./useEnrichmentMutations";

type TermDetail = components["schemas"]["TermDetailResponse"];
type MergeProposal = components["schemas"]["MergeProposalResponse"];

// Mensagens próprias da fusão (blueprint §2.8.4); o `notes_overflow` da E1 fala de outra situação.
function mergeErrorMessage(error: unknown, target: string): string {
  switch (extractApiError(error)?.code) {
    case "merge_stale":
      return `Não foi possível fundir: o termo ${target} mudou. Atualize a página.`;
    case "notes_overflow":
      return "As notas dos dois termos ultrapassariam 2000 caracteres. Edite as notas antes de fundir.";
    default:
      return "Não foi possível fundir os termos. Tente novamente.";
  }
}

interface MergeBannerProps {
  term: TermDetail;
  proposal: MergeProposal;
}

/** RF-009 a RF-011: o termo existente sobrevive; este é absorvido. */
export function MergeBanner({ term, proposal }: MergeBannerProps) {
  const [confirming, setConfirming] = useState(false);
  const merge = useMergeTerm(term.id);
  const dismiss = useDismissMerge(term.id);
  const refresh = useRefreshTerm(term.id);
  const busy = merge.isPending || dismiss.isPending;

  function handleMerge() {
    merge.mutate(
      {
        params: { path: { term_id: term.id } },
        body: { target_id: proposal.id, target_text: proposal.text },
      },
      {
        onSuccess: () => {
          toast.success(`${term.text} foi fundido em ${proposal.text}.`);
        },
        onError: (error) => {
          setConfirming(false);
          toast.error(mergeErrorMessage(error, proposal.text));
          if (extractApiError(error)?.code === "merge_stale") void refresh();
        },
      },
    );
  }

  function handleDismiss() {
    dismiss.mutate(
      { params: { path: { term_id: term.id } } },
      {
        onError: (error) => {
          toast.error(errorMessage(error));
        },
      },
    );
  }

  return (
    <div className="bg-secondary space-y-3 rounded-lg px-3.5 py-3 text-sm">
      <p className="break-words">
        Já existe{" "}
        <Link
          to="/terms/$termId"
          params={{ termId: proposal.id }}
          className="font-medium underline underline-offset-4"
        >
          {proposal.text}
        </Link>
        . Fundir os dois?
      </p>
      <div className="flex flex-wrap gap-2">
        <Button
          size="sm"
          disabled={busy}
          onClick={() => {
            setConfirming(true);
          }}
        >
          Fundir
        </Button>
        <Button size="sm" variant="outline" disabled={busy} onClick={handleDismiss}>
          Manter separados
        </Button>
      </div>
      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title={`Fundir ${term.text} em ${proposal.text}?`}
        description={[
          `As ocorrências, as frases próprias e as notas de ${term.text} passam para ${proposal.text}, e ${term.text} é excluído.`,
          proposal.target_edited &&
            `${proposal.text} será reprocessado e suas edições nele serão substituídas.`,
          term.review && `O progresso de revisão de ${term.text} será descartado.`,
        ]
          .filter(Boolean)
          .join(" ")}
        confirmLabel="Fundir"
        confirmVariant="default"
        pending={merge.isPending}
        onConfirm={handleMerge}
      />
    </div>
  );
}
