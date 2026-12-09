import { screen } from "@testing-library/react";

import { reviewCard, session } from "@/features/review/test-data";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { AppShell } from "./AppShell";

describe("AppShell", () => {
  it("mostra a navegação e o botão de captura", async () => {
    await renderWithRouter(<AppShell>conteúdo</AppShell>, { path: "/" });

    expect(screen.getByRole("link", { name: "Capturar termo" })).toHaveAttribute(
      "href",
      "/capture",
    );
    expect(screen.getByRole("link", { name: "Praticar" })).toHaveAttribute("href", "/practice");
    expect(screen.getByRole("link", { name: "Termos" })).toHaveAttribute("href", "/terms");
    expect(screen.getByRole("link", { name: "Importar" })).toHaveAttribute("href", "/import");
    expect(screen.getByRole("link", { name: "Configurações" })).toHaveAttribute(
      "href",
      "/settings",
    );
  });

  it("mostra a contagem do dia no item Revisar, que leva à tela inicial", async () => {
    server.use(
      http.get("/api/v1/review/session", ({ response }) =>
        response(200).json(session(reviewCard(), { total: 23 })),
      ),
    );
    await renderWithRouter(<AppShell>conteúdo</AppShell>, { path: "/terms" });

    expect(await screen.findByRole("link", { name: "Revisar · 23" })).toHaveAttribute("href", "/");
  });

  it("oculta o botão de captura na sessão de revisão", async () => {
    await renderWithRouter(<AppShell>conteúdo</AppShell>, { path: "/review" });

    expect(screen.getByText("conteúdo")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Capturar termo" })).not.toBeInTheDocument();
  });

  it("oculta o botão de captura na própria tela de captura", async () => {
    await renderWithRouter(<AppShell>conteúdo</AppShell>, { path: "/capture" });

    expect(screen.getByText("conteúdo")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Capturar termo" })).not.toBeInTheDocument();
  });
});
