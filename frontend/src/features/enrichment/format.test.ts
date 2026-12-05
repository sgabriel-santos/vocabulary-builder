import { formatUsd, formatUsdPrecise } from "./format";

describe("formatUsd", () => {
  it.each([
    ["0.50", "US$ 0,50"],
    ["0", "US$ 0,00"],
    ["10.00", "US$ 10,00"],
    ["0.0016", "US$ 0,00"],
  ])("%s → %s", (value, expected) => {
    expect(formatUsd(value)).toBe(expected);
  });
});

describe("formatUsdPrecise", () => {
  it.each([
    ["0.0016", "US$ 0,0016"],
    ["0.5", "US$ 0,50"],
    ["0.123456", "US$ 0,1235"],
    ["0", "US$ 0,00"],
  ])("%s → %s", (value, expected) => {
    expect(formatUsdPrecise(value)).toBe(expected);
  });
});
