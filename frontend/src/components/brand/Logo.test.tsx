import { render, screen } from "@testing-library/react";

import { Logo } from "./Logo";
import { Wordmark } from "./Wordmark";

describe("Logo", () => {
  it("tem nome acessível", () => {
    render(<Logo />);

    expect(screen.getByRole("img", { name: "Nexo" })).toBeInTheDocument();
  });

  it("fica fora da árvore de acessibilidade no modo decorativo", () => {
    const { container } = render(<Logo decorative />);

    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });

  it("no logotipo, o nome é lido só pelo texto", () => {
    render(<Wordmark />);

    expect(screen.getByText("nexo")).toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });
});
