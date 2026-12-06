import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { components } from "@/api/schema";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { SettingsForm } from "./SettingsForm";

type Settings = components["schemas"]["SettingsResponse"];

const SETTINGS: Settings = {
  cefr_level: "B1",
  interests: "tecnologia",
  daily_cost_limit_usd: "0.50",
  spent_today_usd: "0.0032",
  avg_cost_per_term_usd: "0.0016",
  desired_retention: "0.90",
  new_cards_per_day: 10,
  reviews_per_day: 100,
  mastered_stability_days: 60,
  leech_lapses: 5,
};

function serveSettings(initial: Settings = SETTINGS) {
  const sent: unknown[] = [];
  let current = initial;
  server.use(
    http.get("/api/v1/settings", ({ response }) => response(200).json(current)),
    http.put("/api/v1/settings", async ({ request, response }) => {
      const body = (await request.json()) as {
        cefr_level: Settings["cefr_level"];
        interests: string | null;
        daily_cost_limit_usd: string;
      };
      sent.push(body);
      current = { ...current, ...body };
      return response(200).json(current);
    }),
  );
  return sent;
}

describe("SettingsForm", () => {
  it("carrega os valores e mostra o gasto em pt-BR", async () => {
    serveSettings();
    await renderWithRouter(<SettingsForm />);

    expect(await screen.findByRole("combobox", { name: "Nível de inglês" })).toHaveTextContent(
      "B1",
    );
    expect(screen.getByLabelText("Interesses")).toHaveValue("tecnologia");
    expect(screen.getByText("10/500")).toBeInTheDocument();
    expect(screen.getByLabelText("Limite diário de IA (US$)")).toHaveValue("0,50");
    expect(screen.getByText("US$ 0,0032 de US$ 0,50")).toBeInTheDocument();
    expect(screen.getByText("US$ 0,0016")).toBeInTheDocument();
  });

  it("sem custo médio, mostra '—'", async () => {
    serveSettings({ ...SETTINGS, avg_cost_per_term_usd: null, spent_today_usd: "0" });
    await renderWithRouter(<SettingsForm />);

    expect(await screen.findByText("—")).toBeInTheDocument();
    expect(screen.getByText("US$ 0,00 de US$ 0,50")).toBeInTheDocument();
  });

  it("salva convertendo o limite e mostra a confirmação", async () => {
    const sent = serveSettings();
    await renderWithRouter(<SettingsForm />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("combobox", { name: "Nível de inglês" }));
    await user.click(await screen.findByRole("option", { name: "C1" }));
    await user.clear(screen.getByLabelText("Interesses"));
    const limit = screen.getByLabelText("Limite diário de IA (US$)");
    await user.clear(limit);
    await user.type(limit, "0,75");
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(await screen.findByText("Configurações salvas.")).toBeInTheDocument();
    expect(sent).toEqual([
      {
        cefr_level: "C1",
        interests: null,
        daily_cost_limit_usd: "0.75",
        desired_retention: "0.90",
        new_cards_per_day: 10,
        reviews_per_day: 100,
        mastered_stability_days: 60,
        leech_lapses: 5,
      },
    ]);
    expect(screen.getByText("US$ 0,0032 de US$ 0,75")).toBeInTheDocument();
  });

  it.each(["10,01", "abc", ""])("limite %j mostra a mensagem sem chamar a API", async (input) => {
    const sent = serveSettings();
    await renderWithRouter(<SettingsForm />);
    const user = userEvent.setup();

    const limit = await screen.findByLabelText("Limite diário de IA (US$)");
    await user.clear(limit);
    if (input) await user.type(limit, input);
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(screen.getByText("Informe um valor entre US$ 0,00 e US$ 10,00.")).toBeInTheDocument();
    expect(sent).toEqual([]);
  });

  it("mostra o erro do servidor no campo", async () => {
    serveSettings();
    server.use(
      http.put("/api/v1/settings", ({ response }) =>
        response(422).json({ detail: { code: "too_long", field: "interests", max: 500 } }),
      ),
    );
    await renderWithRouter(<SettingsForm />);

    await userEvent.setup().click(await screen.findByRole("button", { name: "Salvar" }));

    expect(await screen.findByText("Interesses aceita até 500 caracteres.")).toBeInTheDocument();
  });
});
