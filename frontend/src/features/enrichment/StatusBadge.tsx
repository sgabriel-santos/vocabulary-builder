import type { components } from "@/api/schema";
import { Badge } from "@/components/ui/badge";

import { isProcessing } from "./polling";

type TermStatus = components["schemas"]["TermStatus"];

interface StatusBadgesProps {
  status: TermStatus;
  mergePending: boolean;
}

/** Selos dos termos que pedem atenção (RF-014); `ready` sem proposta não tem selo. */
export function StatusBadges({ status, mergePending }: StatusBadgesProps) {
  return (
    <>
      {isProcessing(status) && <Badge variant="secondary">Processando</Badge>}
      {status === "failed" && <Badge variant="destructive">Falhou</Badge>}
      {status === "unrecognized" && <Badge variant="outline">Não reconhecido</Badge>}
      {mergePending && <Badge>Fusão pendente</Badge>}
    </>
  );
}
