import { useSyncExternalStore } from "react";

// Fora do React porque o menu de idioma e o "Sair" ficam fora da árvore do formulário.
let unsaved = false;
const listeners = new Set<() => void>();

export function setUnsavedSettings(value: boolean): void {
  if (value === unsaved) return;
  unsaved = value;
  for (const listener of listeners) listener();
}

export const hasUnsavedSettings = () => unsaved;

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export const useUnsavedSettings = () => useSyncExternalStore(subscribe, hasUnsavedSettings);
