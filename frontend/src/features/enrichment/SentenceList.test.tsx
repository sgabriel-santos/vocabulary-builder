import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { occurrence, sentence } from "@/features/terms/test-data";

import { SentenceList } from "./SentenceList";

describe("SentenceList", () => {
  it("mostra frases da IA, próprias e de contexto, identificadas", async () => {
    render(
      <SentenceList
        sentences={[
          sentence(1, { text: "She gave up smoking." }),
          sentence(2, { text: "I won't give up.", origin: "user_written", translation_pt: null }),
        ]}
        occurrences={[
          occurrence(1, { context_sentence: "Never give up on your dreams." }),
          occurrence(2),
        ]}
      />,
    );

    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(3);
    expect(items[0]).toHaveTextContent("She gave up smoking.");
    expect(items[0]).not.toHaveTextContent("sua frase");
    expect(items[1]).toHaveTextContent("I won't give up.sua frase");
    expect(items[2]).toHaveTextContent("Never give up on your dreams.sua frase de contexto");

    // Só a frase da IA tem tradução, revelada ao toque.
    expect(screen.getAllByRole("button", { name: "Mostrar tradução" })).toHaveLength(1);
    await userEvent.setup().click(screen.getByRole("button", { name: "Mostrar tradução" }));
    expect(screen.getByText("Frase 1.")).toBeInTheDocument();
  });

  it("sem frases nem contexto, não mostra a seção", () => {
    const { container } = render(<SentenceList sentences={[]} occurrences={[occurrence(1)]} />);

    expect(container).toBeEmptyDOMElement();
  });
});
