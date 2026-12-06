import { EllipsisIcon } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";

interface CardMenuProps {
  disabled: boolean;
  onSuspend: () => void;
}

/** Menu discreto do cartão (RF-003): suspender exige um toque a mais, para não acontecer sem querer. */
export function CardMenu({ disabled, onSuspend }: CardMenuProps) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex items-center gap-2">
      {open && (
        <Button
          variant="outline"
          size="sm"
          disabled={disabled}
          onClick={() => {
            setOpen(false);
            onSuspend();
          }}
        >
          Suspender cartão
        </Button>
      )}
      <Button
        variant="ghost"
        size="icon"
        aria-label="Mais opções"
        aria-expanded={open}
        onClick={() => {
          setOpen((value) => !value);
        }}
      >
        <EllipsisIcon />
      </Button>
    </div>
  );
}
