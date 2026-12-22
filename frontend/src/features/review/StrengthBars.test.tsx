import { render, screen } from "@testing-library/react";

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
