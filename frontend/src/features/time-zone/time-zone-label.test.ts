import { formatZoneName, timeZoneLabel } from "./time-zone-label";

describe("timeZoneLabel", () => {
  it.each([
    ["America/Manaus", "Horário do Amazonas"],
    ["America/Sao_Paulo", "Horário de Brasília"],
    ["America/Belem", "Horário de Brasília"],
    ["America/Rio_Branco", "Horário do Acre"],
    ["Asia/Seoul", "Horário da Coreia"],
    ["Etc/GMT+4", "Horário UTC−4"],
    ["UTC", "Horário UTC"],
  ])("nomeia %s sem a palavra Padrão", (zone, expected) => {
    expect(timeZoneLabel(zone, new Date("2026-12-27T12:00:00Z"))).toBe(expected);
  });

  it("não devolve nada para uma região desconhecida", () => {
    expect(timeZoneLabel("Mars/Olympus_Mons")).toBeNull();
  });
});

describe("formatZoneName", () => {
  it.each([
    ["GMT+05:30", "Horário UTC+5:30"],
    ["GMT-03:30", "Horário UTC−3:30"],
    ["GMT+13:00", "Horário UTC+13"],
    ["GMT+00:00", "Horário UTC"],
    ["GMT", "Horário UTC"],
    ["Horário Padrão do Amazonas", "Horário do Amazonas"],
  ])("converte %s", (name, expected) => {
    expect(formatZoneName(name)).toBe(expected);
  });
});
