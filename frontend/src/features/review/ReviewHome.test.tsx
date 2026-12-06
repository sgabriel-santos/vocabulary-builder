import { screen } from "@testing-library/react";

import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { ReviewHome } from "./ReviewHome";
import { reviewCard, session } from "./test-data";

function serveSession(body: ReturnType<typeof session>) {
  server.use(http.get("/api/v1/review/session", ({ response }) => response(200).json(body)));
}

describe("ReviewHome", () => {
  it("sem nenhum cartão, explica e oferece a captura", async () => {
    await renderWithRouter(<ReviewHome />);

    expect(
      await screen.findByText(
        "Nenhum cartão ainda. Os termos viram cartões quando o enriquecimento termina.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Capturar termo" })).toHaveAttribute(
      "href",
      "/capture",
    );
  });

  it("tudo em dia mostra a previsão de amanhã", async () => {
    serveSession(session(null, { tomorrow_reviews: 7, tomorrow_new: 10 }));
    await renderWithRouter(<ReviewHome />);

    expect(await screen.findByText("Tudo em dia. Amanhã: ~17 cartões.")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Começar" })).not.toBeInTheDocument();
  });

  it("com cartões mostra o total, os novos, o excedente e o botão Começar", async () => {
    serveSession(session(reviewCard(), { total: 31, reviews: 23, new: 8, beyond_limit: 12 }));
    await renderWithRouter(<ReviewHome />);

    expect(await screen.findByText("31 para hoje · 8 novos")).toBeInTheDocument();
    expect(screen.getByText("+12 além do limite")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Começar" })).toHaveAttribute("href", "/review");
  });

  it("sem excedente não mostra a linha do limite", async () => {
    serveSession(session(reviewCard(), { total: 5, new: 2 }));
    await renderWithRouter(<ReviewHome />);

    expect(await screen.findByText("5 para hoje · 2 novos")).toBeInTheDocument();
    expect(screen.queryByText(/além do limite/)).not.toBeInTheDocument();
  });

  it("limite atingido com vencidas sobrando oferece continuar", async () => {
    serveSession(session(null, { beyond_limit: 9, tomorrow_reviews: 20, tomorrow_new: 5 }));
    await renderWithRouter(<ReviewHome />);

    expect(await screen.findByText("Limite de revisões de hoje atingido.")).toBeInTheDocument();
    expect(screen.getByText("Amanhã: ~25 cartões.")).toBeInTheDocument();
    expect(screen.queryByText(/Tudo em dia/)).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Continuar revisando (9 restantes)" })).toHaveAttribute(
      "href",
      "/review?extend=true",
    );
  });
});
