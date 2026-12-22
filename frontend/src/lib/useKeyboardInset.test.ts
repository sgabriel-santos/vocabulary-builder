import { act, renderHook } from "@testing-library/react";

import { useKeyboardInset } from "./useKeyboardInset";

function stubViewport() {
  const viewport = Object.assign(new EventTarget(), {
    height: window.innerHeight,
    offsetTop: 0,
    scale: 1,
  });
  vi.stubGlobal("visualViewport", viewport);
  return (values: Partial<{ height: number; offsetTop: number; scale: number }>) => {
    act(() => {
      Object.assign(viewport, values);
      viewport.dispatchEvent(new Event("resize"));
    });
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("useKeyboardInset", () => {
  it("acompanha o teclado abrindo, a página rolando e o teclado fechando", () => {
    const resize = stubViewport();
    const { result } = renderHook(() => useKeyboardInset());
    expect(result.current).toBe(0);

    resize({ height: window.innerHeight - 300 });
    expect(result.current).toBe(300);
    resize({ offsetTop: 100 });
    expect(result.current).toBe(200);
    resize({ height: window.innerHeight, offsetTop: 0 });
    expect(result.current).toBe(0);
  });

  it("ignora o zoom de pinça", () => {
    const resize = stubViewport();
    const { result } = renderHook(() => useKeyboardInset());

    resize({ height: window.innerHeight / 2, scale: 2 });

    expect(result.current).toBe(0);
  });

  it("sem suporte a visualViewport devolve zero", () => {
    vi.stubGlobal("visualViewport", null);

    expect(renderHook(() => useKeyboardInset()).result.current).toBe(0);
  });
});
