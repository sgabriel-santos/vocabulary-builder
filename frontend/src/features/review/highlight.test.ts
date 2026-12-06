import { splitHighlight } from "./highlight";

describe("splitHighlight", () => {
  it("separa o trecho marcado", () => {
    expect(splitHighlight("She gave up smoking.", [4, 11])).toEqual({
      before: "She ",
      match: "gave up",
      after: " smoking.",
    });
  });

  it("conta caracteres fora do BMP como um só, como o backend", () => {
    expect(splitHighlight("🔥 She gave up.", [6, 13])?.match).toBe("gave up");
  });

  it.each([
    ["sem marcação", null],
    ["fora da frase", [4, 99]],
    ["vazio", [4, 4]],
    ["negativo", [-1, 3]],
    ["formato inesperado", [1]],
  ])("devolve null quando %s", (_, range) => {
    expect(splitHighlight("She gave up.", range)).toBeNull();
  });
});
