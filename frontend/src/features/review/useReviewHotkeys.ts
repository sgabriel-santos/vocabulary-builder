import { useEffect } from "react";

import { RATINGS, type Rating } from "./labels";

interface Hotkeys {
  revealed: boolean;
  onReveal: () => void;
  onGrade: (rating: Rating) => void;
}

function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

// Com um botão ou link focado (Tab), o espaço é dele: num botão de áudio, toca sem revelar (RF-007).
function isControl(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && ["BUTTON", "A"].includes(target.tagName);
}

/** Desktop: espaço revela o verso; 1 a 4 dão a nota (RF-006, RF-007). */
export function useReviewHotkeys({ revealed, onReveal, onGrade }: Hotkeys) {
  useEffect(() => {
    function handle(event: KeyboardEvent) {
      if (event.ctrlKey || event.metaKey || event.altKey || event.repeat) return;
      if (isTyping(event.target)) return;
      if (!revealed) {
        if (event.key === " " && !isControl(event.target)) {
          event.preventDefault(); // senão a página rola
          onReveal();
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
  }, [revealed, onReveal, onGrade]);
}
