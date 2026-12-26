import { animateSessionEnd } from "./session-end-animation";

function screenWithNumbers() {
  const root = document.createElement("div");
  root.innerHTML =
    '<span data-end="badge"></span><b data-end="number">18</b><b data-end="number">83%</b>';
  document.body.append(root);
  return { root, texts: () => [...root.querySelectorAll("b")].map((node) => node.textContent) };
}

const animate = vi.fn(() => ({ cancel: vi.fn() }));

describe("animateSessionEnd", () => {
  beforeEach(() => {
    animate.mockClear();
    Object.assign(Element.prototype, { animate });
  });
  afterEach(() => {
    vi.restoreAllMocks();
    document.body.innerHTML = "";
    Reflect.deleteProperty(Element.prototype, "animate");
  });

  it("os números sobem do zero até o valor, mantendo o %", async () => {
    const { root, texts } = screenWithNumbers();
    animateSessionEnd(root, false);
    expect(texts()).toEqual(["0", "0%"]);
    await vi.waitFor(() => {
      expect(texts()).toEqual(["18", "83%"]);
    });
    expect(animate).not.toHaveBeenCalled();
  });

  it("sair no meio devolve os valores e retira o confete", () => {
    const { root, texts } = screenWithNumbers();
    const before = document.body.childElementCount;
    const stop = animateSessionEnd(root, true);
    expect(document.body.childElementCount).toBe(before + 1);
    stop();
    expect(texts()).toEqual(["18", "83%"]);
    expect(document.body.childElementCount).toBe(before);
  });

  it("com reduzir movimento, a tela já aparece pronta", () => {
    vi.spyOn(window, "matchMedia").mockReturnValue({ matches: true } as MediaQueryList);
    const { root, texts } = screenWithNumbers();
    animateSessionEnd(root, true);
    expect(texts()).toEqual(["18", "83%"]);
    expect(animate).not.toHaveBeenCalled();
  });
});
