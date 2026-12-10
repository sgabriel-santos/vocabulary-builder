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
  it("mostra os blocos na ordem da RF-008", async () => {
    await renderView();

    const headings = screen.getAllByRole("heading").map((heading) => heading.textContent);
    expect(headings).toEqual(["Por termo", "Correções", "Versão sugerida", "Naturalidade"]);
  });

  it("marca cada termo com rótulo acessível, sentido e explicação", async () => {
    await renderView();

    expect(screen.getByRole("img", { name: "Uso estranho" })).toHaveTextContent("⚠️");
    expect(screen.getByRole("img", { name: "Bem usado" })).toHaveTextContent("✅");
    expect(screen.getByRole("img", { name: "Errado ou ausente" })).toHaveTextContent("❌");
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

  it("naturalidade com o rótulo em pt-BR e o comentário", async () => {
    await renderView();

    const block = screen.getByRole("region", { name: "Naturalidade" });
    expect(within(block).getByText("Compreensível, mas estranho")).toBeInTheDocument();
    expect(screen.getByText("Boa ideia, só ajuste o passado.")).toBeInTheDocument();
  });
});
