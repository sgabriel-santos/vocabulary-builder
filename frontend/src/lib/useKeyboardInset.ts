import { useSyncExternalStore } from "react";

function subscribe(onChange: () => void) {
  const viewport = window.visualViewport;
  viewport?.addEventListener("resize", onChange);
  viewport?.addEventListener("scroll", onChange);
  return () => {
    viewport?.removeEventListener("resize", onChange);
    viewport?.removeEventListener("scroll", onChange);
  };
}

function getInset() {
  const viewport = window.visualViewport;
  // O zoom de pinça também encolhe a área visível, sem teclado nenhum.
  if (!viewport || viewport.scale > 1) return 0;
  return Math.max(0, Math.round(window.innerHeight - viewport.height - viewport.offsetTop));
}

/**
 * Altura do teclado virtual sobre a página. No Chrome do Android ele não encolhe o layout, então
 * cobre o que é `fixed` no rodapé.
 */
export const useKeyboardInset = () => useSyncExternalStore(subscribe, getInset);
