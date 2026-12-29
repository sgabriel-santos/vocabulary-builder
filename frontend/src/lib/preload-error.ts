import { hasOpenAnswer } from "@/features/review/open-answer";
import { hasUnsavedSettings } from "@/features/settings/unsaved-settings";

import { reportChunkFailure } from "./monitoring";
import { reloadPage } from "./reload-page";

const RELOADED_KEY = "nexo:reloaded-after-preload-error";

let failed = false;

export function chunkFailed(): boolean {
  return failed;
}

/**
 * Um arquivo do app não carregou (em geral, trocado por um deploy): recarrega uma vez.
 * Devolve a função que desliga a escuta.
 */
export function listenForPreloadErrors(): () => void {
  function onPreloadError(event: VitePreloadErrorEvent) {
    // Sem isto o erro chega ao router, que recarrega sozinho sem olhar o que o usuário faz.
    event.preventDefault();
    reportChunkFailure(event.payload);
    // Sem a fonte coreana o app funciona: não vale recarregar.
    if (event.payload.message.includes("/fonts-ko-")) return;
    failed = true;
    if (hasOpenAnswer() || hasUnsavedSettings() || sessionStorage.getItem(RELOADED_KEY)) return;
    sessionStorage.setItem(RELOADED_KEY, "1");
    reloadPage();
  }
  window.addEventListener("vite:preloadError", onPreloadError);
  return () => {
    window.removeEventListener("vite:preloadError", onPreloadError);
  };
}
