import { render, screen, within } from "@testing-library/react";

import { payload } from "@/features/terms/test-data";

import { EnrichmentFacts, EnrichmentHeadline } from "./EnrichmentSummary";
import { EnrichmentView } from "./EnrichmentView";

describe("EnrichmentView", () => {
  it("mostra todos os campos de um enriquecimento", () => {
    render(
      <>
        <EnrichmentHeadline payload={payload()} language="en" />
        <EnrichmentFacts payload={payload()} />
        <EnrichmentView payload={payload()} language="en" />
      </>,
    );

    expect(screen.getByText("Pronúncia (IPA):")).toBeInTheDocument();
    expect(screen.getByText("/ɡɪv ˈʌp/")).toBeInTheDocument();
    for (const label of ["phrasal verb", "B1", "neutro", "muito comum"]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
    const list = screen.getByRole("list", { name: "Sentidos" });
    const senses = within(list).getAllByRole("listitem");
    expect(senses[0]).toHaveTextContent("Sentido 1 · phrasal verbto stop trying to do something");
    expect(senses[1]).toHaveTextContent("Sentido 2 · phrasal verbto stop a habit");
    for (const [title, words] of [
      ["Formas", ["gives up", "gave up", "given up", "giving up"]],
      ["Colocações", ["give up hope", "never give up"]],
      ["Sinônimos", ["quit"]],
      ["Antônimos", ["persist"]],
    ] as const) {
      const items = within(screen.getByRole("list", { name: title })).getAllByRole("listitem");
      expect(items.map((item) => item.textContent)).toEqual(words);
    }
    expect(screen.getByText("give in:")).toBeInTheDocument();
    expect(screen.getByText(/Give in é ceder a uma pressão\./)).toBeInTheDocument();
  });

  it("mostra a tradução de cada sentido sem toque", () => {
    render(<EnrichmentView payload={payload()} language="en" />);

    expect(screen.getByText("desistir")).toBeInTheDocument();
    expect(screen.getByText("largar (um hábito)")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Mostrar tradução" })).not.toBeInTheDocument();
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

    for (const title of [
      "Formas",
      "Colocações",
      "Sinônimos",
      "Antônimos",
      "Cuidado com a confusão",
    ]) {
      expect(screen.queryByText(title)).not.toBeInTheDocument();
    }
    expect(screen.getByRole("list", { name: "Sentidos" })).toBeInTheDocument();
  });

  it("coreano mostra romanização, formas por nível de fala e nível de fala", () => {
    const korean = payload({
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
    });
    render(
      <>
        <EnrichmentHeadline payload={korean} language="ko" />
        <EnrichmentFacts payload={korean} />
        <EnrichmentView payload={korean} language="ko" />
      </>,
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
