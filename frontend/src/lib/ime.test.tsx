import { fireEvent, render, screen } from "@testing-library/react";

import { preventImeEnter, textLength } from "./ime";

function Harness() {
  return (
    <form onKeyDown={preventImeEnter}>
      <input aria-label="campo" />
    </form>
  );
}

describe("preventImeEnter", () => {
  it("bloqueia o Enter durante a composição (isComposing)", () => {
    render(<Harness />);
    const notPrevented = fireEvent.keyDown(screen.getByLabelText("campo"), {
      key: "Enter",
      isComposing: true,
    });
    expect(notPrevented).toBe(false);
  });

  it("bloqueia o Enter com keyCode 229 (Safari)", () => {
    render(<Harness />);
    const notPrevented = fireEvent.keyDown(screen.getByLabelText("campo"), {
      key: "Enter",
      keyCode: 229,
    });
    expect(notPrevented).toBe(false);
  });

  it("não bloqueia o Enter normal", () => {
    render(<Harness />);
    const notPrevented = fireEvent.keyDown(screen.getByLabelText("campo"), {
      key: "Enter",
      keyCode: 13,
    });
    expect(notPrevented).toBe(true);
  });
});

describe("textLength", () => {
  it("conta uma sílaba pronta como 1", () => {
    expect(textLength("사")).toBe(1);
  });

  it("compõe jamo em sílaba antes de contar", () => {
    expect(textLength("사")).toBe(1);
  });
});
