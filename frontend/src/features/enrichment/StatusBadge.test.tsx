import { render, screen } from "@testing-library/react";

import type { components } from "@/api/schema";

import { StatusBadges } from "./StatusBadge";

type TermStatus = components["schemas"]["TermStatus"];

const LABELS = ["Processando", "Falhou", "Não reconhecido", "Fusão pendente"];

function shownLabels(status: TermStatus, mergePending = false): string[] {
  const { unmount } = render(<StatusBadges status={status} mergePending={mergePending} />);
  const shown = LABELS.filter((label) => screen.queryByText(label));
  unmount();
  return shown;
}

describe("StatusBadges", () => {
  it.each<[TermStatus, string[]]>([
    ["pending", ["Processando"]],
    ["enriching", ["Processando"]],
    ["failed", ["Falhou"]],
    ["unrecognized", ["Não reconhecido"]],
    ["ready", []],
  ])("%s sem proposta mostra %j", (status, expected) => {
    expect(shownLabels(status)).toEqual(expected);
  });

  it("fusão pendente aparece em qualquer status, junto com o selo do status", () => {
    expect(shownLabels("ready", true)).toEqual(["Fusão pendente"]);
    expect(shownLabels("pending", true)).toEqual(["Processando", "Fusão pendente"]);
  });
});
