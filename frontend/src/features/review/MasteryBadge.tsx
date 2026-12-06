import { Badge } from "@/components/ui/badge";

import { type Mastery, MASTERY_LABELS, SUSPENDED_LABEL } from "./labels";

/** Suspender não muda o domínio, mas a interface mostra "Suspenso" no lugar (RN-013). */
export function MasteryBadge({ mastery, suspended }: { mastery: Mastery; suspended: boolean }) {
  if (suspended) return <Badge variant="outline">{SUSPENDED_LABEL}</Badge>;
  return (
    <Badge variant={mastery === "leech" ? "destructive" : "secondary"}>
      {MASTERY_LABELS[mastery]}
    </Badge>
  );
}
