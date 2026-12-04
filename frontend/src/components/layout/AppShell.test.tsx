import { screen } from "@testing-library/react";

import { renderWithRouter } from "@/test/render";

import { AppShell } from "./AppShell";

describe("AppShell", () => {
  it("mostra a navegação e o botão de captura", async () => {
    await renderWithRouter(<AppShell>conteúdo</AppShell>, { path: "/" });

    expect(screen.getByRole("link", { name: "Capturar termo" })).toHaveAttribute(
      "href",
      "/capture",
    );
    expect(screen.getByRole("link", { name: "Termos" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Importar" })).toHaveAttribute("href", "/import");
    expect(screen.getByRole("link", { name: "Configurações" })).toHaveAttribute(
      "href",
      "/settings",
    );
  });

  it("oculta o botão de captura na própria tela de captura", async () => {
    await renderWithRouter(<AppShell>conteúdo</AppShell>, { path: "/capture" });

    expect(screen.getByText("conteúdo")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Capturar termo" })).not.toBeInTheDocument();
  });
});
