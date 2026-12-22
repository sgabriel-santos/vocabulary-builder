import { ConfirmDialog } from "@/features/terms/ConfirmDialog";

export function DiscardChangesDialog({
  open,
  onCancel,
  onConfirm,
}: {
  open: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  return (
    <ConfirmDialog
      open={open}
      onOpenChange={(next) => {
        if (!next) onCancel();
      }}
      title="Descartar alterações?"
      description="As alterações que você não salvou serão perdidas."
      confirmLabel="Descartar"
      onConfirm={onConfirm}
    />
  );
}
