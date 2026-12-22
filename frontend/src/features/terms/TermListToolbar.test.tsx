import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { FilterChips, SortSelect, TermSearch } from "./TermListToolbar";

const counts = {
  total: 59,
  new: 6,
  learning: 14,
  review: 21,
  mastered: 18,
  leech: 0,
  suspended: 0,
  processing: 0,
  failed: 0,
  unrecognized: 0,
  merge_pending: 0,
};

describe("TermSearch", () => {
  it("envia a busca uma vez, após o debounce", async () => {
    const onQChange = vi.fn();
    render(<TermSearch q="" onQChange={onQChange} />);

    await userEvent.setup().type(screen.getByRole("searchbox", { name: "Buscar termos" }), "give");

    expect(onQChange).not.toHaveBeenCalled();
    await vi.waitFor(() => {
      expect(onQChange).toHaveBeenCalledOnce();
    });
    expect(onQChange).toHaveBeenCalledWith("give");
  });

  it("acompanha mudança externa da busca", () => {
    const { rerender } = render(<TermSearch q="old" onQChange={vi.fn()} />);

    rerender(<TermSearch q="new" onQChange={vi.fn()} />);

    expect(screen.getByRole("searchbox", { name: "Buscar termos" })).toHaveValue("new");
  });
});

describe("FilterChips", () => {
  const names = () => screen.getAllByRole("button").map((button) => button.textContent);

  it("mostra as contagens e esconde os condicionais zerados", () => {
    render(<FilterChips status="all" mastery="all" counts={counts} onChange={vi.fn()} />);

    expect(names()).toEqual([
      "Todos · 59",
      "Novos · 6",
      "Aprendendo · 14",
      "Em revisão · 21",
      "Dominados · 18",
      "Problemáticos · 0",
    ]);
    expect(screen.getByRole("button", { name: "Todos · 59" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("mostra os condicionais com termos, no fim da fila", () => {
    render(
      <FilterChips
        status="all"
        mastery="all"
        counts={{
          ...counts,
          processing: 1,
          failed: 2,
          unrecognized: 3,
          suspended: 4,
          merge_pending: 5,
        }}
        onChange={vi.fn()}
      />,
    );

    expect(names().slice(6)).toEqual([
      "Em preparo · 1",
      "Falhou · 2",
      "Não reconhecido · 3",
      "Suspensos · 4",
      "Fusão pendente · 5",
    ]);
  });

  it("cada chip define um filtro e zera o outro", async () => {
    const onChange = vi.fn();
    render(
      <FilterChips
        status="failed"
        mastery="all"
        counts={{ ...counts, failed: 1 }}
        onChange={onChange}
      />,
    );
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Novos · 6" }));
    expect(onChange).toHaveBeenLastCalledWith({ status: "all", mastery: "new" });
    await user.click(screen.getByRole("button", { name: "Falhou · 1" }));
    expect(onChange).toHaveBeenLastCalledWith({ status: "failed", mastery: "all" });
  });
});

describe("SortSelect", () => {
  it("mostra a ordenação atual e envia a escolhida", async () => {
    const onSortChange = vi.fn();
    render(<SortSelect sort="last_seen" onSortChange={onSortChange} />);
    const user = userEvent.setup();

    const trigger = screen.getByRole("combobox", { name: "Ordenação" });
    expect(trigger).toHaveTextContent("Visto por último");
    await user.click(trigger);
    await user.click(await screen.findByRole("option", { name: "Alfabética" }));

    expect(onSortChange).toHaveBeenCalledWith("alpha");
  });
});
