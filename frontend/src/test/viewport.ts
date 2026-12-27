import { onTestFinished, vi } from "vitest";

/** Simula a largura da janela nas consultas `min-width`; o padrão do `setup.ts` é o celular. */
export function mockDesktop(width = 1440): void {
  const spy = vi.spyOn(window, "matchMedia").mockImplementation((query) => {
    const min = /min-width:\s*(\d+)px/.exec(query)?.[1];
    return {
      matches: min !== undefined && width >= Number(min),
      media: query,
      onchange: null,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      dispatchEvent: () => false,
    } as unknown as MediaQueryList;
  });
  onTestFinished(() => {
    spy.mockRestore();
  });
}

/** Liga "reduzir movimento". */
export function mockReducedMotion(): void {
  const spy = vi.spyOn(window, "matchMedia").mockImplementation((query) => {
    return {
      matches: query.includes("prefers-reduced-motion"),
      media: query,
      onchange: null,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      dispatchEvent: () => false,
    } as unknown as MediaQueryList;
  });
  onTestFinished(() => {
    spy.mockRestore();
  });
}
