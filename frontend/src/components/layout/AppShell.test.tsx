import { screen, within } from "@testing-library/react";

import { reviewCard, session } from "@/features/review/test-data";
import { emptyProgress, emptySummary, http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { mockDesktop } from "@/test/viewport";

import { AppShell } from "./AppShell";

function renderShell(path: string) {
  return renderWithRouter(<AppShell>conteúdo</AppShell>, { path });
}

function hrefs(links: HTMLElement[]) {
  return links.map((link) => link.getAttribute("href"));
}

function serveGoal(remaining: number) {
  server.use(
    http.get("/api/v1/review/session", ({ response }) =>
      response(200).json(
        session(reviewCard(), { goal: { done: 8, total: 12, remaining, beyond: 0 } }),
      ),
    ),
    http.get("/api/v1/progress", ({ response }) =>
      response(200).json({ ...emptyProgress(), situation: "studied_today", current_streak: 12 }),
    ),
  );
}

const current = () =>
  screen.getAllByRole("link").filter((link) => link.getAttribute("aria-current") === "page");

describe("AppShell no celular", () => {
  it("tem a barra inferior, com um só link por destino", async () => {
    await renderShell("/terms");

    const nav = screen.getByRole("navigation", { name: "Navegação principal" });
    expect(hrefs(within(nav).getAllByRole("link"))).toEqual([
      "/",
      "/review",
      "/capture",
      "/practice",
      "/terms",
    ]);
    expect(within(nav).getByRole("link", { name: "Adicionar termo" })).toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(5);
  });

  it("no Início mostra o idioma e as configurações no topo", async () => {
    await renderShell("/");

    expect(screen.getByRole("link", { name: "Configurações" })).toHaveAttribute(
      "href",
      "/settings",
    );
    expect(await screen.findByRole("button", { name: "Idioma: Inglês" })).toBeInTheDocument();
  });

  it("não mostra a contagem em Revisar", async () => {
    serveGoal(4);
    await renderShell("/terms");

    expect(screen.getByRole("link", { name: "Revisar" })).toHaveTextContent(/^Revisar$/);
  });

  it.each([
    ["/", "/"],
    ["/terms/abc", "/terms"],
    ["/practice/history", "/practice"],
    ["/capture", "/capture"],
    ["/streak", "/"],
  ])("em %s destaca o item de %s", async (path, href) => {
    await renderShell(path);

    expect(hrefs(current())).toEqual([href]);
  });
});

describe("AppShell no desktop", () => {
  it("tem o menu lateral, com um só link por destino", async () => {
    mockDesktop();
    await renderShell("/terms");

    expect(hrefs(screen.getAllByRole("link"))).toEqual([
      "/capture",
      "/",
      "/review",
      "/practice",
      "/terms",
      "/import",
      "/settings",
    ]);
    expect(screen.getByRole("link", { name: "Adicionar termo" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Idioma: Inglês" })).toBeInTheDocument();
    expect(hrefs(current())).toEqual(["/terms"]);
  });

  it("mostra os cartões restantes em Revisar e o cartão da ofensiva", async () => {
    mockDesktop();
    serveGoal(4);
    await renderShell("/terms");

    expect(
      await screen.findByRole("link", { name: /^Revisar.*4 cartões restantes$/ }),
    ).toHaveAttribute("href", "/review");
    expect(
      await screen.findByRole("link", {
        name: "Ofensiva de 12 dias. Meta de hoje: 8 de 12 cartões",
      }),
    ).toHaveAttribute("href", "/streak");
  });

  it("sem cartões restantes não mostra contagem", async () => {
    mockDesktop();
    serveGoal(0);
    await renderShell("/terms");

    await screen.findByRole("link", { name: /^Ofensiva/ });
    expect(screen.getByRole("link", { name: "Revisar" })).toHaveTextContent(/^Revisar$/);
  });

  it.each(["/", "/streak"])("em %s não mostra o cartão da ofensiva", async (path) => {
    mockDesktop();
    serveGoal(4);
    await renderShell(path);

    await screen.findByRole("link", { name: /4 cartões restantes/ });
    expect(screen.queryByRole("link", { name: /^Ofensiva/ })).not.toBeInTheDocument();
  });
});

describe("AppShell na revisão", () => {
  it.each(["celular", "desktop"])("no %s não desenha navegação", async (layout) => {
    if (layout === "desktop") mockDesktop();
    server.use(
      http.get("/api/v1/review/session", ({ response }) =>
        response(200).json({ summary: emptySummary(), card: null, upcoming_audio: [] }),
      ),
    );
    await renderShell("/review");

    expect(screen.getByText("conteúdo")).toBeInTheDocument();
    expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});
