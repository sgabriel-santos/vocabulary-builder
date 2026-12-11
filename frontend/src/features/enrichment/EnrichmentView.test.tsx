import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { payload } from "@/features/terms/test-data";

import { EnrichmentView } from "./EnrichmentView";

describe("EnrichmentView", () => {
  it("mostra todos os campos de um enriquecimento", () => {
    render(<EnrichmentView payload={payload()} language="en" />);

    expect(screen.getByText("Pronúncia (IPA):")).toBeInTheDocument();
    expect(screen.getByText("/ɡɪv ˈʌp/")).toBeInTheDocument();
    for (const label of ["phrasal verb", "B1", "neutro", "muito comum"]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
    const senses = screen.getAllByRole("listitem").slice(0, 2);
    expect(senses[0]).toHaveTextContent("Sentido 1 · phrasal verbto stop trying to do something");
    expect(senses[1]).toHaveTextContent("Sentido 2 · phrasal verbto stop a habit");
    expect(screen.getByText("gives up, gave up, given up, giving up")).toBeInTheDocument();
    expect(screen.getByText("give up hope, never give up")).toBeInTheDocument();
    expect(screen.getByText("quit")).toBeInTheDocument();
    expect(screen.getByText("persist")).toBeInTheDocument();
    expect(screen.getByText("give in")).toBeInTheDocument();
    expect(screen.getByText(/Give in é ceder a uma pressão\./)).toBeInTheDocument();
  });

  it("oculta a tradução de cada sentido até o toque", async () => {
    render(<EnrichmentView payload={payload()} language="en" />);
    const user = userEvent.setup();

    expect(screen.queryByText("desistir")).not.toBeInTheDocument();
    const firstSense = screen.getByText("to stop trying to do something").closest("li");
    await user.click(
      within(firstSense ?? document.body).getByRole("button", { name: "Mostrar tradução" }),
    );

    expect(screen.getByText("desistir")).toBeInTheDocument();
    expect(screen.queryByText("largar (um hábito)")).not.toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Mostrar tradução" })).toHaveLength(1);
  });

  it("a tradução também é revelada pelo teclado", async () => {
    render(<EnrichmentView payload={payload()} language="en" />);
    const user = userEvent.setup();

    await user.tab();
    await user.keyboard("{Enter}");

    expect(screen.getByText("desistir")).toBeInTheDocument();
  });

  it("omite blocos com listas vazias", () => {
    render(
      <EnrichmentView
        language="en"
        payload={payload({
          inflections: [],
          collocations: [],
          synonyms: [],
          antonyms: [],
          common_confusions: [],
        })}
      />,
    );

    for (const title of ["Formas", "Colocações", "Sinônimos", "Antônimos", "Confusões comuns"]) {
      expect(screen.queryByText(title)).not.toBeInTheDocument();
    }
    expect(screen.getByText("Sentidos")).toBeInTheDocument();
  });

  it("coreano mostra romanização, conjugações e nível de fala", () => {
    render(
      <EnrichmentView
        language="ko"
        payload={payload({
          pronunciation: "meogda",
          inflections: null,
          speech_level: "polite",
          conjugations: {
            dictionary: "먹다",
            present_polite: "먹어요",
            past_polite: "먹었어요",
            formal: "먹습니다",
          },
        })}
      />,
    );

    expect(screen.getByText("Romanização:")).toBeInTheDocument();
    expect(screen.getByText("Polido (존댓말)")).toBeInTheDocument();
    expect(screen.getByText("Conjugações")).toBeInTheDocument();
    for (const text of ["Dicionário", "먹어요", "Passado polido", "먹습니다"]) {
      expect(screen.getByText(text)).toBeInTheDocument();
    }
    expect(screen.queryByText("Formas")).not.toBeInTheDocument();
  });

  it("coreano sem conjugações omite a seção", () => {
    render(
      <EnrichmentView
        language="ko"
        payload={payload({ inflections: null, conjugations: null, speech_level: null })}
      />,
    );

    expect(screen.queryByText("Conjugações")).not.toBeInTheDocument();
  });

  it("mostra a definição exibida do sentido", () => {
    const base = payload();
    const [first, ...rest] = base.senses;
    if (!first) throw new Error("sentido ausente");
    render(
      <EnrichmentView
        language="ko"
        payload={{
          ...base,
          senses: [{ ...first, display_definition: "parar de tentar" }, ...rest],
        }}
      />,
    );

    expect(screen.getByText("parar de tentar")).toBeInTheDocument();
  });
});
