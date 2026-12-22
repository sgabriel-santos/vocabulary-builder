import { render, screen } from "@testing-library/react";

import { ActionBand } from "./ActionBand";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ActionBand", () => {
  it("sobe acima do teclado virtual", () => {
    vi.stubGlobal(
      "visualViewport",
      Object.assign(new EventTarget(), {
        height: window.innerHeight - 300,
        offsetTop: 0,
        scale: 1,
      }),
    );
    render(<ActionBand />);

    expect(screen.getByRole("group", { name: "Ações do cartão" })).toHaveStyle({ bottom: "300px" });
  });
});
