import { costLimitInput, parseCostLimit } from "./cost-limit";

describe("parseCostLimit", () => {
  it.each([
    ["0,50", "0.50"],
    ["0.5", "0.50"],
    [" 1 ", "1.00"],
    ["0", "0.00"],
    ["10", "10.00"],
    ["10,00", "10.00"],
  ])("%j → %s", (input, expected) => {
    expect(parseCostLimit(input)).toBe(expected);
  });

  it.each(["", "abc", "-1", "10,01", "11", "0,505", "1.000,00", "1e2"])(
    "%j é inválido",
    (input) => {
      expect(parseCostLimit(input)).toBeUndefined();
    },
  );
});

describe("costLimitInput", () => {
  it("formata com vírgula e duas casas", () => {
    expect(costLimitInput("0.5")).toBe("0,50");
    expect(costLimitInput("10.00")).toBe("10,00");
  });
});
