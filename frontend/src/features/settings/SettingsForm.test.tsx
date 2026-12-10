import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { components } from "@/api/schema";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { SettingsForm } from "./SettingsForm";

type Settings = components["schemas"]["SettingsResponse"];

const SETTINGS: Settings = {
  language: {
    language: "en",
    name: "Inglês",
    cefr_level: "B1",
    new_cards_per_day: 10,
    reviews_per_day: 100,
  },
  interests: "tecnologia",
  daily_cost_limit_usd: "0.50",
  spent_today_usd: "0.0032",
  avg_cost_per_term_usd: "0.0016",
  desired_retention: "0.90",
  mastered_stability_days: 60,
  leech_lapses: 5,
  autoplay_term: false,
  autoplay_sentence: false,
};

function serveSettings(initial: Settings = SETTINGS) {
  const sent: unknown[] = [];
  let current = initial;
  server.use(
    http.get("/api/v1/settings", ({ response }) => response(200).json(current)),
    http.put("/api/v1/settings", async ({ request, response }) => {
      const body = (await request.json()) as {
        language: { cefr_level: Settings["language"]["cefr_level"] };
        interests: string | null;
        daily_cost_limit_usd: string;
        desired_retention: string;
      };
      sent.push(body);
      current = { ...current, ...body, language: { ...current.language, ...body.language } };
      return response(200).json(current);
    }),
  );
  return sent;
}

describe("SettingsForm", () => {
  it("carrega os valores e mostra o gasto em pt-BR", async () => {
    serveSettings();
    await renderWithRouter(<SettingsForm />);

    expect(await screen.findByRole("combobox", { name: "Nível em inglês" })).toHaveTextContent(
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

    await user.click(await screen.findByRole("combobox", { name: "Nível em inglês" }));
    await user.click(await screen.findByRole("option", { name: "C1" }));
    await user.clear(screen.getByLabelText("Interesses"));
    const limit = screen.getByLabelText("Limite diário de IA (US$)");
    await user.clear(limit);
    await user.type(limit, "0,75");
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(await screen.findByText("Configurações salvas.")).toBeInTheDocument();
    expect(sent).toEqual([
      {
        language: { language: "en", cefr_level: "C1", new_cards_per_day: 10, reviews_per_day: 100 },
        interests: null,
        daily_cost_limit_usd: "0.75",
        desired_retention: "0.90",
        mastered_stability_days: 60,
        leech_lapses: 5,
        autoplay_term: false,
        autoplay_sentence: false,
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

  describe("seção do idioma", () => {
    it("mostra o nome do idioma e o rótulo do nível em minúsculas", async () => {
      serveSettings({
        ...SETTINGS,
        language: { ...SETTINGS.language, language: "ko", name: "Coreano", cefr_level: "A1" },
      });
      await renderWithRouter(<SettingsForm />);

      expect(await screen.findByText("Idioma: Coreano")).toBeInTheDocument();
      expect(screen.getByRole("combobox", { name: "Nível em coreano" })).toHaveTextContent("A1");
    });

    it("salva enviando o idioma exibido", async () => {
      const sent = serveSettings({
        ...SETTINGS,
        language: { ...SETTINGS.language, language: "ko", name: "Coreano" },
      });
      await renderWithRouter(<SettingsForm />);

      await userEvent.setup().click(await screen.findByRole("button", { name: "Salvar" }));

      expect(await screen.findByText("Configurações salvas.")).toBeInTheDocument();
      expect(sent[0]).toMatchObject({ language: { language: "ko", cefr_level: "B1" } });
    });
  });

  describe("seção Revisão", () => {
    it("carrega os valores com a retenção em vírgula e as explicações", async () => {
      serveSettings();
      await renderWithRouter(<SettingsForm />);

      expect(await screen.findByLabelText("Retenção desejada")).toHaveValue("0,90");
      expect(screen.getByLabelText("Novos por dia")).toHaveValue("10");
      expect(screen.getByLabelText("Revisões por dia")).toHaveValue("100");
      expect(screen.getByLabelText("Dias para dominado")).toHaveValue("60");
      expect(screen.getByLabelText("Lapsos para problemático")).toHaveValue("5");
      expect(
        screen.getByText(
          "Chance de lembrar quando o cartão volta. Mais alta = mais revisões por dia.",
        ),
      ).toBeInTheDocument();
    });

    it('envia "0,92" como 0.92 e os inteiros editados', async () => {
      const sent = serveSettings();
      await renderWithRouter(<SettingsForm />);
      const user = userEvent.setup();

      const retention = await screen.findByLabelText("Retenção desejada");
      await user.clear(retention);
      await user.type(retention, "0,92");
      const newPerDay = screen.getByLabelText("Novos por dia");
      await user.clear(newPerDay);
      await user.type(newPerDay, "0");
      await user.click(screen.getByRole("button", { name: "Salvar" }));

      expect(await screen.findByText("Configurações salvas.")).toBeInTheDocument();
      expect(sent[0]).toMatchObject({
        desired_retention: "0.92",
        language: { language: "en", new_cards_per_day: 0, reviews_per_day: 100 },
        mastered_stability_days: 60,
        leech_lapses: 5,
      });
      expect(screen.getByLabelText("Retenção desejada")).toHaveValue("0,92");
    });

    it.each([
      ["Retenção desejada", "0,98", "Informe uma retenção entre 0,80 e 0,97."],
      ["Novos por dia", "51", "Informe de 0 a 50 novos por dia."],
      ["Revisões por dia", "9", "Informe de 10 a 500 revisões por dia."],
      ["Dias para dominado", "366", "Informe de 14 a 365 dias."],
      ["Lapsos para problemático", "1,5", "Informe de 2 a 20 lapsos."],
    ])("%s = %j mostra a mensagem sem chamar a API", async (label, input, message) => {
      const sent = serveSettings();
      await renderWithRouter(<SettingsForm />);
      const user = userEvent.setup();

      const field = await screen.findByLabelText(label);
      await user.clear(field);
      await user.type(field, input);
      await user.click(screen.getByRole("button", { name: "Salvar" }));

      expect(screen.getByText(message)).toBeInTheDocument();
      expect(field).toHaveAttribute("aria-invalid", "true");
      expect(sent).toEqual([]);
    });

    it("mostra o 422 do servidor no campo", async () => {
      serveSettings();
      server.use(
        http.put("/api/v1/settings", ({ response }) =>
          response(422).json({
            detail: { code: "invalid_leech_threshold", field: "leech_lapses" },
          }),
        ),
      );
      await renderWithRouter(<SettingsForm />);

      await userEvent.setup().click(await screen.findByRole("button", { name: "Salvar" }));

      expect(await screen.findByText("Informe de 2 a 20 lapsos.")).toBeInTheDocument();
      expect(screen.getByLabelText("Lapsos para problemático")).toHaveAttribute(
        "aria-invalid",
        "true",
      );
      expect(screen.queryByText(/Não foi possível concluir/)).not.toBeInTheDocument();
    });
  });

  describe("seção Áudio", () => {
    it("carrega os interruptores desligados por padrão, com a explicação", async () => {
      serveSettings();
      await renderWithRouter(<SettingsForm />);

      expect(
        await screen.findByRole("switch", { name: "Tocar o termo automaticamente" }),
      ).not.toBeChecked();
      expect(
        screen.getByRole("switch", { name: "Tocar a frase automaticamente" }),
      ).not.toBeChecked();
      expect(
        screen.getByText("Toca quando a frente do cartão aparece na revisão."),
      ).toBeInTheDocument();
    });

    it("carrega os valores salvos", async () => {
      serveSettings({ ...SETTINGS, autoplay_term: true, autoplay_sentence: false });
      await renderWithRouter(<SettingsForm />);

      expect(
        await screen.findByRole("switch", { name: "Tocar o termo automaticamente" }),
      ).toBeChecked();
      expect(
        screen.getByRole("switch", { name: "Tocar a frase automaticamente" }),
      ).not.toBeChecked();
    });

    it("alternar e salvar envia os dois campos", async () => {
      const sent = serveSettings({ ...SETTINGS, autoplay_term: true });
      await renderWithRouter(<SettingsForm />);
      const user = userEvent.setup();

      await user.click(
        await screen.findByRole("switch", { name: "Tocar o termo automaticamente" }),
      );
      await user.click(screen.getByRole("switch", { name: "Tocar a frase automaticamente" }));
      await user.click(screen.getByRole("button", { name: "Salvar" }));

      expect(await screen.findByText("Configurações salvas.")).toBeInTheDocument();
      expect(sent[0]).toMatchObject({ autoplay_term: false, autoplay_sentence: true });
      expect(screen.getByRole("switch", { name: "Tocar a frase automaticamente" })).toBeChecked();
    });
  });
});
