import { render, screen } from "@testing-library/react";

import { MasteryBadge } from "./MasteryBadge";
import { StrengthBars } from "./StrengthBars";

describe("StrengthBars", () => {
  it.each([0, 1, 2, 3, 4, 5])(
    "força %i tem rótulo acessível e posições preenchidas",
    (strength) => {
      const { container } = render(<StrengthBars strength={strength} />);

      expect(
        screen.getByRole("img", { name: `Força ${String(strength)} de 5` }),
      ).toBeInTheDocument();
      expect(container.querySelectorAll('[data-filled="true"]')).toHaveLength(strength);
    },
  );
});

describe("MasteryBadge", () => {
  it("mostra o rótulo do domínio", () => {
    render(<MasteryBadge mastery="leech" suspended={false} />);
    expect(screen.getByText("Problemático")).toBeInTheDocument();
  });

  it("suspenso substitui o rótulo", () => {
    render(<MasteryBadge mastery="review" suspended />);
    expect(screen.getByText("Suspenso")).toBeInTheDocument();
    expect(screen.queryByText("Em revisão")).not.toBeInTheDocument();
  });
});
