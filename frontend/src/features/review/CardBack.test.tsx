import { screen } from "@testing-library/react";

import { renderWithRouter } from "@/test/render";

import { CardBack } from "./CardBack";
import { recognitionCard } from "./test-data";

describe("CardBack", () => {
  it("a tradução da frase fica no bloco do sentido dela, uma vez só", async () => {
    const card = recognitionCard();
    await renderWithRouter(
      <CardBack
        term={card.term}
        back={{ ...card.back, sentence_translation: "Tradução da frase." }}
        leech={card.leech}
        busy={false}
        onSuspend={vi.fn()}
      />,
    );

    const translation = screen.getByText("Tradução da frase.");
    expect(translation.parentElement).toHaveTextContent(/sentido da frase/);
  });

  it("coreano mostra romanização e nível de fala", async () => {
    const base = recognitionCard();
    const card = recognitionCard({
      term: {
        ...base.term,
        text: "먹다",
        language: "ko",
        pronunciation: "meogda",
        speech_level: "polite",
      },
    });
    await renderWithRouter(
      <CardBack
        term={card.term}
        back={card.back}
        leech={card.leech}
        busy={false}
        onSuspend={vi.fn()}
      />,
    );

    expect(screen.getByText("meogda")).toBeInTheDocument();
    expect(screen.getByText("Romanização")).toBeInTheDocument();
    expect(screen.getByText("Polido (존댓말)")).toBeInTheDocument();
    expect(screen.queryByLabelText("Formas por nível de fala")).not.toBeInTheDocument();
  });

  it("coreano mostra as formas do presente nos três níveis", async () => {
    const base = recognitionCard();
    const card = recognitionCard({
      term: {
        ...base.term,
        text: "소중하다",
        language: "ko",
        pronunciation: "sojunghada",
        speech_forms: { informal: "소중해", polite: "소중해요", formal: "소중합니다" },
      },
    });
    await renderWithRouter(
      <CardBack
        term={card.term}
        back={card.back}
        leech={card.leech}
        busy={false}
        onSuspend={vi.fn()}
      />,
    );

    const forms = screen.getByLabelText("Formas por nível de fala");
    expect(forms).toHaveTextContent("Informal (해): 소중해");
    expect(forms).toHaveTextContent("Polido (해요): 소중해요");
    expect(forms).toHaveTextContent("Formal (합니다): 소중합니다");
  });

  it("coreano com romanização vazia ainda mostra o nível de fala", async () => {
    const base = recognitionCard();
    const card = recognitionCard({
      term: {
        ...base.term,
        text: "먹다",
        language: "ko",
        pronunciation: "",
        speech_level: "polite",
      },
    });
    await renderWithRouter(
      <CardBack
        term={card.term}
        back={card.back}
        leech={card.leech}
        busy={false}
        onSuspend={vi.fn()}
      />,
    );

    expect(screen.getByText("Polido (존댓말)")).toBeInTheDocument();
  });

  it("inglês não mostra nível de fala", async () => {
    const card = recognitionCard();
    await renderWithRouter(
      <CardBack
        term={card.term}
        back={card.back}
        leech={card.leech}
        busy={false}
        onSuspend={vi.fn()}
      />,
    );

    expect(screen.getByText("IPA")).toBeInTheDocument();
    expect(screen.queryByText(/Polido|Informal|Honorífico/)).not.toBeInTheDocument();
  });
});
