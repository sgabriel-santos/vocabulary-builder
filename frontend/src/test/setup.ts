import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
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
