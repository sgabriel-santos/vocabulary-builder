import { formatDue } from "./format-due";

describe("formatDue", () => {
  it.each([
    [0, "hoje"],
    [1, "amanhã"],
    [4, "em 4 dias"],
    [-1, "atrasado há 1 dia"],
    [-3, "atrasado há 3 dias"],
    [null, "Ainda não revisado"],
  ])("%s → %s", (days, text) => {
    expect(formatDue(days, false)).toBe(text);
  });

  it("suspenso prevalece sobre a data", () => {
    expect(formatDue(4, true)).toBe("Suspenso");
  });
});
