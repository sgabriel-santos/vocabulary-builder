import { screen } from "@testing-library/react";

import { renderWithRouter } from "@/test/render";

import { CardBack } from "./CardBack";
import { reviewCard } from "./test-data";

describe("CardBack", () => {
  it("coreano mostra romanização e nível de fala", async () => {
    const base = reviewCard();
    const card = reviewCard({
      term: {
        ...base.term,
        text: "먹다",
        language: "ko",
        pronunciation: "meogda",
        speech_level: "polite",
      },
    });
    await renderWithRouter(<CardBack card={card} busy={false} onSuspend={vi.fn()} />);

    expect(screen.getByText("meogda")).toBeInTheDocument();
    expect(screen.getByText(/^Romanização:/)).toBeInTheDocument();
    expect(screen.getByText("Polido (존댓말)")).toBeInTheDocument();
  });

  it("coreano com romanização vazia ainda mostra o nível de fala", async () => {
    const base = reviewCard();
    const card = reviewCard({
      term: {
        ...base.term,
        text: "먹다",
        language: "ko",
        pronunciation: "",
        speech_level: "polite",
      },
    });
    await renderWithRouter(<CardBack card={card} busy={false} onSuspend={vi.fn()} />);

    expect(screen.getByText("Polido (존댓말)")).toBeInTheDocument();
  });

  it("inglês não mostra nível de fala", async () => {
    await renderWithRouter(<CardBack card={reviewCard()} busy={false} onSuspend={vi.fn()} />);

    expect(screen.getByText(/^Pronúncia \(IPA\):/)).toBeInTheDocument();
    expect(screen.queryByText(/Polido|Informal|Honorífico/)).not.toBeInTheDocument();
  });
});
