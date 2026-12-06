import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { TermListToolbar } from "./TermListToolbar";

function renderToolbar(props: Partial<Parameters<typeof TermListToolbar>[0]> = {}) {
  const onQChange = vi.fn();
  const onSortChange = vi.fn();
  const onStatusChange = vi.fn();
  const onMasteryChange = vi.fn();
  render(
    <TermListToolbar
      q=""
      sort="recent"
      status="all"
      mastery="all"
      onQChange={onQChange}
      onSortChange={onSortChange}
      onStatusChange={onStatusChange}
      onMasteryChange={onMasteryChange}
      {...props}
    />,
  );
  return { onQChange, onSortChange, onStatusChange, onMasteryChange };
}

describe("TermListToolbar", () => {
  it("envia a busca uma vez, após o debounce", async () => {
    const { onQChange } = renderToolbar();
    const user = userEvent.setup();

    await user.type(screen.getByRole("searchbox", { name: "Buscar termos" }), "give");

    expect(onQChange).not.toHaveBeenCalled();
    await vi.waitFor(() => {
      expect(onQChange).toHaveBeenCalledOnce();
    });
    expect(onQChange).toHaveBeenCalledWith("give");
  });

  it("mostra a ordenação atual e envia a escolhida", async () => {
    const { onSortChange } = renderToolbar({ sort: "last_seen" });
    const user = userEvent.setup();

    const trigger = screen.getByRole("combobox", { name: "Ordenação" });
    expect(trigger).toHaveTextContent("Visto por último");
    await user.click(trigger);
    await user.click(await screen.findByRole("option", { name: "Alfabética" }));

    expect(onSortChange).toHaveBeenCalledWith("alpha");
  });

  it("mostra o filtro de status atual e envia o escolhido", async () => {
    const { onStatusChange } = renderToolbar({ status: "failed" });
    const user = userEvent.setup();

    const trigger = screen.getByRole("combobox", { name: "Status" });
    expect(trigger).toHaveTextContent("Falhou");
    await user.click(trigger);
    await user.click(await screen.findByRole("option", { name: "Fusão pendente" }));

    expect(onStatusChange).toHaveBeenCalledWith("merge_pending");
  });

  it("mostra o filtro de domínio atual e envia o escolhido", async () => {
    const { onMasteryChange } = renderToolbar({ mastery: "leech" });
    const user = userEvent.setup();

    const trigger = screen.getByRole("combobox", { name: "Domínio" });
    expect(trigger).toHaveTextContent("Problemático");
    await user.click(trigger);
    await user.click(await screen.findByRole("option", { name: "Sem cartão" }));

    expect(onMasteryChange).toHaveBeenCalledWith("no_card");
  });

  it("acompanha mudança externa da busca", () => {
    const props = {
      sort: "recent" as const,
      status: "all" as const,
      mastery: "all" as const,
      onQChange: vi.fn(),
      onSortChange: vi.fn(),
      onStatusChange: vi.fn(),
      onMasteryChange: vi.fn(),
    };
    const { rerender } = render(<TermListToolbar q="old" {...props} />);

    rerender(<TermListToolbar q="new" {...props} />);

    expect(screen.getByRole("searchbox", { name: "Buscar termos" })).toHaveValue("new");
  });
});
