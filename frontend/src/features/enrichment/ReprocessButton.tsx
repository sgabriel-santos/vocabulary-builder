import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";

import { useReprocess } from "./useReprocess";

type TermDetail = components["schemas"]["TermDetailResponse"];

export function ReprocessButton({ term }: { term: TermDetail }) {
  const reprocess = useReprocess(term);

  if (!reprocess.available) return null;

  return (
    <>
      <Button variant="outline" size="sm" disabled={reprocess.pending} onClick={reprocess.start}>
        Reprocessar
      </Button>
      {reprocess.dialog}
    </>
  );
}
