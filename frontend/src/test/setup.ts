import "@testing-library/jest-dom/vitest";

import { cleanup, configure } from "@testing-library/react";
import { toast } from "sonner";

import { server } from "./server";

// O jsdom não implementa matchMedia (o Toaster do sonner consulta o tema do sistema)
// nem pointer capture (usada ao clicar num toast, no gesto de arrastar para dispensar).
Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    dispatchEvent: () => false,
  }),
});
Object.assign(Element.prototype, {
  setPointerCapture: () => undefined,
  releasePointerCapture: () => undefined,
  hasPointerCapture: () => false,
});

// O do jsdom só escreve "Not implemented" no terminal.
window.scrollTo = () => undefined;

// Com todos os arquivos em paralelo, o 1 s padrão do findBy/waitFor não basta (ver testTimeout).
configure({ asyncUtilTimeout: 3_000 });

beforeAll(() => {
  server.listen({ onUnhandledFrame: "error" });
});
afterEach(() => {
  cleanup();
  // O store do sonner é global e reenvia os toasts ativos a cada novo Toaster.
  toast.dismiss();
  server.resetHandlers();
});
afterAll(() => {
  server.close();
});
