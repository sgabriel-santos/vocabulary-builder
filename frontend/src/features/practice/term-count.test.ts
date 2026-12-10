import { DEFAULT_TERM_COUNT, loadTermCount, saveTermCount } from "./term-count";

const KEY = "vocab.practice.termCount";

describe("term-count", () => {
  afterEach(() => {
    window.localStorage.clear();
    vi.restoreAllMocks();
  });

  it("usa 3 quando não há escolha salva", () => {
    expect(loadTermCount()).toBe(3);
    expect(DEFAULT_TERM_COUNT).toBe(3);
  });

  it("lembra a última escolha", () => {
    saveTermCount(4);

    expect(window.localStorage.getItem(KEY)).toBe("4");
    expect(loadTermCount()).toBe(4);
  });

  it.each(["1", "5", "abc", "", "3.5"])("valor inválido %j vira 3", (stored) => {
    window.localStorage.setItem(KEY, stored);

    expect(loadTermCount()).toBe(3);
  });

  it("tolera armazenamento bloqueado", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new DOMException("blocked", "SecurityError");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new DOMException("blocked", "SecurityError");
    });

    expect(() => {
      saveTermCount(2);
    }).not.toThrow();
    expect(loadTermCount()).toBe(3);
  });
});
