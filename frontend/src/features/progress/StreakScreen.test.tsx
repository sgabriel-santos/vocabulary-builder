import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { emptyProgress, http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { mockDesktop } from "@/test/viewport";

import { StreakScreen } from "./StreakScreen";

// Dezembro de 2026 começa numa terça; 6 é domingo e 7, segunda.
const STUDIED = ["2026-12-05", "2026-12-06", "2026-12-07", "2026-12-22"];

function serve(firstDay: string | null = "2026-10-15") {
  server.use(
    http.get("/api/v1/progress", ({ response }) =>
      response(200).json({
        ...emptyProgress(),
        situation: firstDay ? "studied_today" : "never",
        current_streak: firstDay ? 1 : 0,
        best_streak: firstDay ? 3 : 0,
        total_days: firstDay ? 4 : 0,
        first_day: firstDay,
      }),
    ),
    http.get("/api/v1/progress/calendar", ({ request, response }) => {
      const month = new URL(request.url).searchParams.get("month") ?? "";
      return response(200).json({
        month,
        days: firstDay ? STUDIED.filter((day) => day.startsWith(month)) : [],
      });
    }),
  );
}

async function open() {
  await renderWithRouter(<StreakScreen />, { path: "/streak" });
  return userEvent.setup();
}

const month = (name: string) => screen.findByRole("region", { name });
const previous = () => screen.getByRole("button", { name: "Mês anterior" });
const next = () => screen.getByRole("button", { name: "Próximo mês" });

describe("StreakScreen", () => {
  it("mostra os totais e um mês com os dias anunciados e não clicáveis", async () => {
    serve();
    await open();

    const december = await month("Dezembro 2026");
    expect(screen.getByText("Hoje já conta")).toBeInTheDocument();
    expect(screen.getByText("Total estudado")).toBeInTheDocument();
    expect(
      await within(december).findByRole("img", { name: "22 de dezembro, hoje, estudado" }),
    ).toBeInTheDocument();
    expect(
      within(december).getByRole("img", { name: "4 de dezembro, não estudado" }),
    ).toBeInTheDocument();
    expect(within(december).getByRole("img", { name: "23 de dezembro" })).toBeInTheDocument();
    expect(within(december).getByText("4 dias estudados")).toBeInTheDocument();
    expect(within(december).getAllByRole("button")).toHaveLength(2);
    expect(screen.getAllByRole("region", { name: /2026/ })).toHaveLength(1);
  });

  it("a faixa liga dias seguidos e não passa do domingo para a segunda", async () => {
    serve();
    await open();

    const saturday = await screen.findByRole("img", { name: "5 de dezembro, estudado" });
    const sunday = screen.getByRole("img", { name: "6 de dezembro, estudado" });
    const monday = screen.getByRole("img", { name: "7 de dezembro, estudado" });
    expect(saturday).toHaveAttribute("data-linked-after");
    expect(sunday).toHaveAttribute("data-linked-before");
    expect(sunday).not.toHaveAttribute("data-linked-after");
    expect(monday).not.toHaveAttribute("data-linked-before");
  });

  it("navega do mês atual até o do primeiro dia estudado", async () => {
    serve();
    const user = await open();

    await month("Dezembro 2026");
    expect(next()).toBeDisabled();
    await user.click(previous());
    await user.click(previous());

    expect(await month("Outubro 2026")).toBeInTheDocument();
    expect(previous()).toBeDisabled();
    expect(next()).toBeEnabled();
  });

  it.each([
    ["celular", () => undefined],
    ["desktop", mockDesktop],
  ])("mantém o foco no botão ao trocar de mês (%s)", async (_, setWidth) => {
    setWidth();
    serve("2026-08-15");
    const user = await open();
    await month("Dezembro 2026");
    previous().focus();

    await user.keyboard("{Enter}");
    expect(await month("Novembro 2026")).toBeInTheDocument();
    expect(previous()).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(await month("Outubro 2026")).toBeInTheDocument();

    next().focus();
    await user.keyboard("{Enter}");
    expect(await month("Novembro 2026")).toBeInTheDocument();
    expect(next()).toHaveFocus();
  });

  it("no desktop mostra dois meses", async () => {
    mockDesktop();
    serve();
    const user = await open();

    await month("Dezembro 2026");
    expect(screen.getByRole("region", { name: "Novembro 2026" })).toBeInTheDocument();
    await user.click(previous());

    expect(await month("Outubro 2026")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Novembro 2026" })).toBeInTheDocument();
    expect(previous()).toBeDisabled();
  });

  it.each([
    ["celular", () => undefined],
    ["desktop", mockDesktop],
  ])("no %s tem o voltar para o Início", async (_, layout) => {
    layout();
    serve();
    await open();

    expect(await screen.findByRole("link", { name: "Voltar" })).toHaveAttribute("href", "/");
  });

  it("nunca estudou: um só mês, sem navegação, também no desktop", async () => {
    mockDesktop();
    serve(null);
    await open();

    await month("Dezembro 2026");
    expect(screen.getAllByRole("region", { name: /2026/ })).toHaveLength(1);
    expect(previous()).toBeDisabled();
    expect(next()).toBeDisabled();
  });

  it.each([
    ["America/Manaus", "à meia-noite no horário do Amazonas."],
    ["America/Sao_Paulo", "à meia-noite no horário de Brasília."],
    ["Etc/GMT+4", "à meia-noite no horário UTC−4."],
    ["Mars/Olympus_Mons", "à meia-noite."],
  ])("o rodapé diz de quem é o horário (%s)", async (timeZone, ending) => {
    server.use(
      http.get("/api/v1/progress", ({ response }) =>
        response(200).json({ ...emptyProgress(), time_zone: timeZone }),
      ),
    );
    await open();

    expect(await screen.findByText(/O dia vira/)).toHaveTextContent(`O dia vira ${ending}`);
  });

  it("erro oferece nova tentativa", async () => {
    let calls = 0;
    server.use(
      http.get("/api/v1/progress", ({ response }) => {
        calls += 1;
        return calls === 1
          ? response.untyped(HttpResponse.json({}, { status: 500 }))
          : response(200).json(emptyProgress());
      }),
    );
    const user = await open();

    await user.click(await screen.findByRole("button", { name: "Tentar de novo" }));

    expect(await month("Dezembro 2026")).toBeInTheDocument();
  });
});
