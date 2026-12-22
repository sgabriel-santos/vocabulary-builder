import { CircleHelpIcon, EllipsisIcon, PauseIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

import { GRADE_HELP_TITLE } from "./labels";

interface CardMenuProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  disabled: boolean;
  onHelp: () => void;
  onSuspend: () => void;
}

/** Menu discreto do cartão (RF-003): suspender exige um toque a mais, para não acontecer sem querer. */
export function CardMenu({ open, onOpenChange, disabled, onHelp, onSuspend }: CardMenuProps) {
  return (
    <DropdownMenu open={open} onOpenChange={onOpenChange}>
      <DropdownMenuTrigger render={<Button variant="ghost" size="icon" aria-label="Mais opções" />}>
        <EllipsisIcon aria-hidden="true" className="text-muted-foreground size-5.5" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-auto min-w-60">
        <DropdownMenuItem className="px-3" onClick={onHelp}>
          <CircleHelpIcon aria-hidden="true" />
          {GRADE_HELP_TITLE}
        </DropdownMenuItem>
        <DropdownMenuItem className="px-3" disabled={disabled} onClick={onSuspend}>
          <PauseIcon aria-hidden="true" />
          Suspender cartão
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
