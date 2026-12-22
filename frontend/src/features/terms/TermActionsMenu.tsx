import {
  EllipsisIcon,
  PauseIcon,
  PencilIcon,
  PlayIcon,
  RotateCwIcon,
  Trash2Icon,
} from "lucide-react";

import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useReprocess } from "@/features/enrichment/useReprocess";
import { useSuspendTerm } from "@/features/review/useSuspendTerm";

type TermDetail = components["schemas"]["TermDetailResponse"];

interface TermActionsMenuProps {
  term: TermDetail;
  onEdit: () => void;
  onDelete: () => void;
}

export function TermActionsMenu({ term, onEdit, onDelete }: TermActionsMenuProps) {
  const reprocess = useReprocess(term);
  const suspend = useSuspendTerm(term.id);
  const { review } = term;

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger
          render={<Button variant="ghost" size="icon" aria-label="Ações do termo" />}
        >
          <EllipsisIcon aria-hidden="true" className="text-muted-foreground size-5.5" />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-auto min-w-52">
          <DropdownMenuItem className="px-3" onClick={onEdit}>
            <PencilIcon aria-hidden="true" />
            Editar termo
          </DropdownMenuItem>
          {reprocess.available && (
            <DropdownMenuItem
              className="px-3"
              disabled={reprocess.pending}
              onClick={reprocess.start}
            >
              <RotateCwIcon aria-hidden="true" />
              Reprocessar
            </DropdownMenuItem>
          )}
          {review && (
            <DropdownMenuItem
              className="px-3"
              disabled={suspend.pending}
              onClick={() => {
                suspend.toggle(review);
              }}
            >
              {review.suspended ? (
                <PlayIcon aria-hidden="true" />
              ) : (
                <PauseIcon aria-hidden="true" />
              )}
              {review.suspended ? "Reativar" : "Suspender"}
            </DropdownMenuItem>
          )}
          <DropdownMenuItem className="px-3" variant="destructive" onClick={onDelete}>
            <Trash2Icon aria-hidden="true" />
            Excluir termo
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      {reprocess.dialog}
    </>
  );
}
