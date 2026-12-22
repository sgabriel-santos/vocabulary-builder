import type { ReactNode } from "react";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { cn } from "@/lib/utils";

interface ConfirmDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  confirmLabel?: string;
  confirmVariant?: "destructive" | "default";
  pending?: boolean;
  /** Folha no rodapé, no celular (quadro "ExcluirTermo"). */
  sheet?: boolean;
  onConfirm: () => void;
}

/** Confirmação de ação destrutiva ou irreversível; quem chama fecha o diálogo quando a ação termina. */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel = "Excluir",
  confirmVariant = "destructive",
  pending = false,
  sheet = false,
  onConfirm,
}: ConfirmDialogProps) {
  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent
        overlayClassName={cn(
          sheet && "bg-foreground/55 supports-backdrop-filter:backdrop-blur-none",
        )}
        className={cn(
          sheet &&
            "top-auto bottom-0 translate-y-0 gap-3 rounded-t-3xl rounded-b-none px-5 pt-6 pb-[calc(1.5rem+env(safe-area-inset-bottom))] data-[size=default]:max-w-full sm:top-1/2 sm:bottom-auto sm:-translate-y-1/2 sm:rounded-3xl sm:pb-6 data-[size=default]:sm:max-w-105",
        )}
      >
        <AlertDialogHeader className={cn(sheet && "place-items-start gap-3 text-left")}>
          <AlertDialogTitle className={cn(sheet && "text-[1.375rem] font-bold")}>
            {title}
          </AlertDialogTitle>
          {description && (
            <AlertDialogDescription className={cn(sheet && "text-base leading-[1.55]")}>
              {description}
            </AlertDialogDescription>
          )}
        </AlertDialogHeader>
        <AlertDialogFooter
          className={cn(
            sheet && "mx-0 mt-2 mb-0 grid grid-cols-2 gap-2.5 border-0 bg-transparent p-0",
          )}
        >
          <AlertDialogCancel disabled={pending} size={sheet ? "lg" : "default"}>
            Cancelar
          </AlertDialogCancel>
          <AlertDialogAction
            variant={confirmVariant}
            size={sheet ? "lg" : "default"}
            className={cn(
              sheet && "bg-destructive hover:bg-destructive/90 text-white shadow-[0_3px_0_#7F1523]",
            )}
            disabled={pending}
            onClick={onConfirm}
          >
            {confirmLabel}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
