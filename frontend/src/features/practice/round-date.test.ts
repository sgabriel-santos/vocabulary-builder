import { formatRoundDate } from "./round-date";

// Sem "Z": horário local, para o teste não depender do fuso da máquina.
const NOW = new Date("2026-12-22T15:00:00");

describe("formatRoundDate", () => {
  it.each([
    ["2026-12-22T10:42:00", "Hoje, 10:42"],
    ["2026-12-21T21:15:00", "Ontem, 21:15"],
    ["2026-12-20T08:30:00", "20/12, 08:30"],
    ["2025-12-20T08:30:00", "20/12/2025, 08:30"],
  ])("%s → %s", (iso, expected) => {
    expect(formatRoundDate(iso, NOW)).toBe(expected);
  });
});
