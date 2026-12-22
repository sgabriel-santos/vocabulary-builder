import { useEffect } from "react";

import { RATINGS, type Rating } from "./labels";

interface Hotkeys {
  answered: boolean;
  /** `null`: o espaço não revela (múltipla escolha e lacuna). */
  onReveal: (() => void) | null;
  /** Nota sugerida, registrada pelo Enter. */
  suggested: Rating | null;
  onGrade: (rating: Rating) => void;
  /** `false` com o menu ou um diálogo do cartão aberto. */
  enabled: boolean;
}

function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

// A tecla que fecha o menu chega aqui já com ele fechado: o alvo ainda diz de onde veio.
function isInOverlay(target: EventTarget | null): boolean {
  return (
    target instanceof Element &&
    target.closest('[role="menu"], [role="dialog"], [role="alertdialog"]') !== null
  );
}

// Com um botão ou link focado (Tab), o espaço é dele: num botão de áudio, toca sem revelar (RF-007).
function isControl(target: EventTarget | null): boolean {
  // Botão desabilitado (a opção da MC depois da resposta) não reage ao Enter: o atalho vale.
  if (target instanceof HTMLButtonElement && target.disabled) return false;
  return target instanceof HTMLElement && ["BUTTON", "A"].includes(target.tagName);
}

/** Desktop: espaço revela (reconhecimento e escuta); 1 a 4 dão a nota; Enter, a sugerida (RF-012). */
export function useReviewHotkeys({ answered, onReveal, suggested, onGrade, enabled }: Hotkeys) {
  useEffect(() => {
    if (!enabled) return;
    function handle(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey || event.repeat) return;
      if (isTyping(event.target) || isInOverlay(event.target)) return;
      if (!answered) {
        if (onReveal && event.key === " " && !isControl(event.target)) {
          event.preventDefault(); // senão a página rola
          onReveal();
        }
        return;
      }
      if (event.key === "Enter") {
        if (suggested && !isControl(event.target)) {
          event.preventDefault();
          onGrade(suggested);
        }
        return;
      }
      const index = ["1", "2", "3", "4"].indexOf(event.key);
      const rating = RATINGS[index];
      if (rating) {
        event.preventDefault();
        onGrade(rating.value);
      }
    }
    window.addEventListener("keydown", handle);
    return () => {
      window.removeEventListener("keydown", handle);
    };
  }, [answered, onReveal, suggested, onGrade, enabled]);
}
