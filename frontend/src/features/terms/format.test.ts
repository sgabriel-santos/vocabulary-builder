import { formatDate, formatTimestamp } from "./format";

describe("formatTimestamp", () => {
  it.each([
    [0, "0:00"],
    [59, "0:59"],
    [222, "3:42"],
    [3600, "1:00:00"],
    [3725, "1:02:05"],
  ])("%i s → %s", (seconds, expected) => {
    expect(formatTimestamp(seconds)).toBe(expected);
  });
});

describe("formatDate", () => {
  // Meio-dia UTC: a data é a mesma em qualquer fuso do Brasil.
  const iso = "2026-03-05T12:00:00Z";

  it("formata só a data em pt-BR", () => {
    expect(formatDate(iso)).toBe("05/03/2026");
  });

  it("inclui a hora quando pedido", () => {
    expect(formatDate(iso, { withTime: true })).toMatch(/^05\/03\/2026,? \d{2}:\d{2}$/);
  });
});
