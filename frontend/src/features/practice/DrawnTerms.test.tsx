import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { DrawnTerms } from "./DrawnTerms";
import { drawnTerm, termId } from "./test-data";

function renderTerms(props: Partial<Parameters<typeof DrawnTerms>[0]> = {}) {
  const onSwap = vi.fn();
  render(
    <DrawnTerms
      terms={[drawnTerm(1), drawnTerm(2, { senses: [] })]}
      fixed={false}
      swapDisabled={false}
      unavailable={new Set()}
      onSwap={onSwap}
      {...props}
    />,
  );
  return { onSwap };
}

describe("DrawnTerms", () => {
  it("mostra o texto do termo sem os significados", () => {
    renderTerms();

    expect(screen.getByText("term 1")).toBeInTheDocument();
    expect(screen.queryByText(/definition 1/)).not.toBeInTheDocument();
  });

  it("'Ver significados' mostra e esconde os sentidos", async () => {
    renderTerms();
    const user = userEvent.setup();
    const toggle = screen.getByRole("button", { name: "Ver significados: term 1" });

    await user.click(toggle);
    expect(screen.getByText(/definition 1 — tradução 1/)).toBeInTheDocument();
    expect(toggle).toHaveAttribute("aria-expanded", "true");

    await user.click(toggle);
    expect(screen.queryByText(/definition 1/)).not.toBeInTheDocument();
  });

  it("termo sem enriquecimento avisa que não há significados", async () => {
    renderTerms();

    await userEvent.setup().click(screen.getByRole("button", { name: "Ver significados: term 2" }));

    expect(screen.getByText("Este termo ainda não tem significados")).toBeInTheDocument();
  });

  it("'Trocar' avisa qual termo trocar", async () => {
    const { onSwap } = renderTerms();

    await userEvent.setup().click(screen.getByRole("button", { name: "Trocar: term 2" }));

    expect(onSwap).toHaveBeenCalledWith(termId(2));
  });

  it("'Trocar' fica desativado sem outro termo elegível", () => {
    renderTerms({ swapDisabled: true });

    expect(screen.getByRole("button", { name: "Trocar: term 1" })).toBeDisabled();
  });

  it("termos fixos não têm 'Trocar', mas seguem com 'Ver significados'", () => {
    renderTerms({ fixed: true });

    expect(screen.queryByRole("button", { name: /Trocar/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ver significados: term 1" })).toBeInTheDocument();
  });

  it("marca o termo indisponível", () => {
    renderTerms({ unavailable: new Set([termId(1)]) });

    expect(screen.getByRole("alert")).toHaveTextContent(
      "O termo term 1 não está mais disponível. Troque-o para continuar.",
    );
  });
});
