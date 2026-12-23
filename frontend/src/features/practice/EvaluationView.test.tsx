import { screen, within } from "@testing-library/react";

import { renderWithRouter } from "@/test/render";

import { EvaluationView } from "./EvaluationView";
import { attempt, readyAudio } from "./test-data";

function renderView(overrides: Parameters<typeof attempt>[0] = {}) {
  const current = attempt(overrides);
  return renderWithRouter(
    <EvaluationView
      evaluation={current.evaluation}
      suggestedAudio={current.suggested_audio}
      onAudioRefresh={() => Promise.resolve()}
    />,
  );
}

describe("EvaluationView", () => {
  it("mostra o resumo antes dos blocos", async () => {
    await renderView();

    const headings = screen.getAllByRole("heading").map((heading) => heading.textContent);
    expect(headings).toEqual(["Por termo", "Correções", "Versão sugerida"]);
    const summary = screen.getByRole("region", { name: "Resumo" });
    expect(summary).toHaveTextContent("1/3");
    expect(summary).toHaveTextContent("termos bem usados");
  });

  it.each([
    [0, 3, false],
    [1, 3, false],
    [1, 2, true],
    [2, 3, true],
  ])("resumo com %i/%i termos bem usados: verde = %s", async (good, total, green) => {
    const { evaluation } = attempt();
    const terms = evaluation.terms.slice(0, total).map((term, index) => ({
      ...term,
      verdict: index < good ? ("good" as const) : ("wrong" as const),
    }));
    await renderView({ evaluation: { ...evaluation, terms } });

    const summary = screen.getByRole("region", { name: "Resumo" });
    expect(summary).toHaveTextContent(`${String(good)}/${String(total)}`);
    expect(summary).toHaveClass(green ? "bg-success-soft" : "bg-warning-soft");
  });

  it("marca cada termo com selo de texto, sentido e explicação", async () => {
    await renderView();

    const [first, second, third] = within(
      screen.getByRole("region", { name: "Por termo" }),
    ).getAllByRole("listitem");
    expect(first).toHaveTextContent("Uso estranho");
    expect(second).toHaveTextContent("Bem usado");
    expect(third).toHaveTextContent("Errado ou ausente");
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(screen.getByText("term 1")).toBeInTheDocument();
    expect(screen.getByText(/to stop trying/)).toBeInTheDocument();
    expect(screen.getByText("Passado irregular: gave up.")).toBeInTheDocument();
    expect(screen.getByText("O termo não aparece no texto.")).toBeInTheDocument();
  });

  it("mostra as correções", async () => {
    await renderView();

    expect(screen.getByText("gived up")).toBeInTheDocument();
    expect(screen.getByText("gave up")).toBeInTheDocument();
    expect(screen.getByText("Passado irregular.")).toBeInTheDocument();
  });

  it("sem correções diz que o texto está correto", async () => {
    const base = attempt();
    await renderView({ evaluation: { ...base.evaluation, corrections: [] } });

    expect(screen.getByText("Nenhuma correção: o texto está correto.")).toBeInTheDocument();
  });

  it("versão sugerida com ouvir e ouvir devagar", async () => {
    await renderView();

    expect(screen.getByText("I gave up because I was grumpy.")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Ouvir: I gave up because I was grumpy." }),
    ).not.toHaveAttribute("aria-disabled");
    expect(
      screen.getByRole("button", { name: "Ouvir devagar: I gave up because I was grumpy." }),
    ).toBeInTheDocument();
  });

  it("áudio que falhou oferece 'Gerar áudio de novo'", async () => {
    await renderView({ suggested_audio: { ...readyAudio(), status: "failed" } });

    expect(screen.getByRole("button", { name: "Gerar áudio de novo" })).toBeInTheDocument();
  });

  it("naturalidade em pt-BR com o comentário, no resumo", async () => {
    await renderView();

    expect(screen.getByRole("region", { name: "Resumo" })).toHaveTextContent(
      "Naturalidade: compreensível, mas estranho. Boa ideia, só ajuste o passado.",
    );
  });

  it("sem comentário, a naturalidade fica sem ponto final", async () => {
    const base = attempt();
    await renderView({ evaluation: { ...base.evaluation, comment_pt: "" } });

    expect(screen.getByText("Naturalidade: compreensível, mas estranho")).toBeInTheDocument();
  });
});
