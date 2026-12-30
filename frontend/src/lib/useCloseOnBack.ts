import { useEffect, useEffectEvent } from "react";

/** O voltar do Android fecha o painel em vez de sair da tela. */
export function useCloseOnBack(open: boolean, onClose: () => void): void {
  const onBack = useEffectEvent(onClose);
  useEffect(() => {
    if (!open || !("CloseWatcher" in window)) return;
    const watcher = new CloseWatcher();
    watcher.onclose = () => {
      onBack();
    };
    return () => {
      watcher.destroy();
    };
  }, [open]);
}
