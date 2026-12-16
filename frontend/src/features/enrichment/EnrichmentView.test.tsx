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

  it("coreano mostra romanização, formas por nível de fala e nível de fala", () => {
    render(
      <EnrichmentView
        language="ko"
        payload={payload({
          pronunciation: "meogda",
          inflections: null,
          speech_level: "polite",
          speech_forms: {
            informal: "먹어",
            polite: "먹어요",
            formal: "먹습니다",
            informal_past: "먹었어",
            polite_past: "먹었어요",
            formal_past: "먹었습니다",
          },
        })}
      />,
    );

    expect(screen.getByText("Romanização:")).toBeInTheDocument();
    expect(screen.getByText("Polido (존댓말)")).toBeInTheDocument();
    expect(screen.getByText("Formas por nível de fala")).toBeInTheDocument();
    const formal = screen.getByRole("row", { name: /Formal \(합니다\)/ });
    expect(formal).toHaveTextContent("먹습니다");
    expect(formal).toHaveTextContent("먹었습니다");
    expect(screen.getByRole("columnheader", { name: "Passado" })).toBeInTheDocument();
    expect(screen.queryByText("Formas")).not.toBeInTheDocument();
  });

  it("expressão coreana mostra só o presente de cada nível", () => {
    render(
      <EnrichmentView
        language="ko"
        payload={payload({
          inflections: null,
          speech_forms: { informal: "고마워", polite: "고마워요", formal: "감사합니다" },
        })}
      />,
    );

    expect(screen.getByRole("row", { name: /Informal \(해\)/ })).toHaveTextContent("고마워");
    expect(screen.queryByRole("columnheader", { name: "Passado" })).not.toBeInTheDocument();
  });

  it("coreano sem formas por nível de fala omite a seção", () => {
    render(
      <EnrichmentView
        language="ko"
        payload={payload({ inflections: null, speech_forms: null, speech_level: null })}
      />,
    );

    expect(screen.queryByText("Formas por nível de fala")).not.toBeInTheDocument();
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
