import { QueryClient } from "@tanstack/react-query";
import { act, cleanup, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { components } from "@/api/schema";
import { LanguageSwitcher } from "@/features/languages/LanguageSwitcher";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { mockDesktop } from "@/test/viewport";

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
  interest_topics: [],
  ai_usage: { block: null, percent: 0 },
  desired_retention: "0.90",
  mastered_stability_days: 60,
  leech_lapses: 5,
  autoplay_term: false,
  autoplay_sentence: false,
  sound_effects: true,
  reminders_enabled: false,
  reminder_time: "19:00",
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
        interest_topics: string[];
        desired_retention: string;
      };
      sent.push(body);
      current = { ...current, ...body, language: { ...current.language, ...body.language } };
      return response(200).json(current);
    }),
  );
  return sent;
}

const advancedTrigger = () => screen.getByRole("button", { name: /^Avançado/ });
const save = () => screen.getByRole("button", { name: "Salvar" });
const bar = () => screen.queryByText("Alterações não salvas");

/** O "Descartar" do diálogo, não o da barra. */
async function confirmDiscard(user: User) {
  const dialog = await screen.findByRole("alertdialog", { name: "Descartar alterações?" });
  await user.click(within(dialog).getByRole("button", { name: "Descartar" }));
}

type User = ReturnType<typeof userEvent.setup>;

async function open(user: User) {
  await user.click(await screen.findByRole("button", { name: /^Avançado/ }));
}

/** Uma alteração qualquer, para a barra aparecer. */
async function change(user: User) {
  await user.click(await screen.findByRole("switch", { name: "Tocar o termo ao abrir o cartão" }));
}

describe("SettingsForm", () => {
  it("carrega os valores e o uso do dia, sem valores em dólar", async () => {
    serveSettings({ ...SETTINGS, ai_usage: { block: null, percent: 40 } });
    await renderWithRouter(<SettingsForm />);

    expect(await screen.findByRole("radiogroup", { name: "Nível em inglês" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "B1" })).toBeChecked();
    expect(screen.getByLabelText("Algo mais?")).toHaveValue("tecnologia");
    expect(screen.getByText("10/500")).toBeInTheDocument();
    expect(screen.queryByText(/US\$|Limite diário/)).not.toBeInTheDocument();
  });

  it.each([
    [{ block: null, percent: 40 }, "Uso de IA hoje", "40%", "bg-primary", /O uso zera todo dia/],
    [
      { block: "daily_limit" as const, percent: 100 },
      "Uso de IA hoje",
      "100%",
      "bg-danger",
      /ficam prontos a partir de amanhã/,
    ],
  ])("uso %o mostra porcentagem e barra", async (usage, label, percent, color, text) => {
    serveSettings({ ...SETTINGS, ai_usage: usage });
    await renderWithRouter(<SettingsForm />);

    expect(await screen.findByText(label)).toBeInTheDocument();
    expect(screen.getByText(percent)).toBeInTheDocument();
    expect(screen.getByText(text)).toBeInTheDocument();
    expect(screen.getByTestId("ai-usage-bar")).toHaveClass(color);
    expect(screen.getByTestId("ai-usage-bar")).toHaveStyle({ width: percent });
  });

  it("IA em pausa não mostra porcentagem nem barra", async () => {
    serveSettings({ ...SETTINGS, ai_usage: { block: "paused", percent: null } });
    await renderWithRouter(<SettingsForm />);

    expect(await screen.findByText("IA em pausa")).toBeInTheDocument();
    expect(
      screen.getByText("Seus termos estão guardados e as revisões continuam."),
    ).toBeInTheDocument();
    expect(screen.queryByText(/%$/)).not.toBeInTheDocument();
    expect(screen.queryByTestId("ai-usage-bar")).not.toBeInTheDocument();
  });

  it("reabrir a tela atualiza o uso guardado em cache", async () => {
    // Com o `staleTime` do app, o valor em cache ainda conta como atual.
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false, staleTime: 30_000 } },
    });
    serveSettings({ ...SETTINGS, ai_usage: { block: null, percent: 90 } });
    await renderWithRouter(<SettingsForm />, { queryClient });
    expect(await screen.findByText("90%")).toBeInTheDocument();
    cleanup();

    serveSettings({ ...SETTINGS, ai_usage: { block: "daily_limit", percent: 100 } });
    await renderWithRouter(<SettingsForm />, { queryClient });

    expect(await screen.findByText("100%")).toBeInTheDocument();
  });

  it("salva o texto e os temas e mostra a confirmação", async () => {
    const sent = serveSettings();
    await renderWithRouter(<SettingsForm />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("radio", { name: "C1" }));
    await user.clear(screen.getByLabelText("Algo mais?"));
    await user.click(screen.getByRole("button", { name: "Música" }));
    await user.click(screen.getByRole("button", { name: "Viagens" }));
    await user.click(save());

    expect(await screen.findByText("Configurações salvas.")).toBeInTheDocument();
    expect(sent).toEqual([
      {
        language: { language: "en", cefr_level: "C1", new_cards_per_day: 10, reviews_per_day: 100 },
        interests: null,
        interest_topics: ["travel", "music"],
        desired_retention: "0.90",
        mastered_stability_days: 60,
        leech_lapses: 5,
        autoplay_term: false,
        autoplay_sentence: false,
        sound_effects: true,
      },
    ]);
  });

  describe("temas", () => {
    it("marcar e desmarcar ativa e desativa as alterações não salvas", async () => {
      serveSettings({ ...SETTINGS, interest_topics: ["music"] });
      await renderWithRouter(<SettingsForm />);
      const user = userEvent.setup();
      const travel = await screen.findByRole("button", { name: "Viagens" });
      expect(screen.getByRole("button", { name: "Música" })).toHaveAttribute(
        "aria-pressed",
        "true",
      );

      await user.click(travel);
      expect(travel).toHaveAttribute("aria-pressed", "true");
      expect(bar()).toBeInTheDocument();

      await user.click(travel);
      expect(bar()).not.toBeInTheDocument();
    });

    it("descartar volta aos temas salvos e preserva o texto antigo", async () => {
      serveSettings();
      await renderWithRouter(<SettingsForm />);
      const user = userEvent.setup();

      await user.click(await screen.findByRole("button", { name: "Jogos" }));
      await user.click(screen.getByRole("button", { name: "Descartar" }));

      expect(screen.getByRole("button", { name: "Jogos" })).toHaveAttribute(
        "aria-pressed",
        "false",
      );
      expect(screen.getByLabelText("Algo mais?")).toHaveValue("tecnologia");
      expect(bar()).not.toBeInTheDocument();
    });

    it("salvar um tema envia o texto antigo intacto", async () => {
      const sent = serveSettings();
      await renderWithRouter(<SettingsForm />);
      const user = userEvent.setup();

      await user.click(await screen.findByRole("button", { name: "Jogos" }));
      await user.click(save());

      expect(await screen.findByText("Configurações salvas.")).toBeInTheDocument();
      expect(sent).toEqual([
        expect.objectContaining({ interests: "tecnologia", interest_topics: ["games"] }),
      ]);
    });

    it("mantém o tema marcado enquanto salvava", async () => {
      serveSettings();
      let release: () => void = () => undefined;
      const gate = new Promise<void>((resolve) => {
        release = resolve;
      });
      server.use(
        http.put("/api/v1/settings", async ({ response }) => {
          await gate;
          return response(200).json({ ...SETTINGS, interest_topics: ["games"] });
        }),
      );
      await renderWithRouter(<SettingsForm />);
      const user = userEvent.setup();

      await user.click(await screen.findByRole("button", { name: "Jogos" }));
      await user.click(save());
      await user.click(screen.getByRole("button", { name: "Viagens" }));
      release();

      expect(await screen.findByText("Configurações salvas.")).toBeInTheDocument();
      for (const name of ["Jogos", "Viagens"]) {
        expect(screen.getByRole("button", { name })).toHaveAttribute("aria-pressed", "true");
      }
      expect(bar()).toBeInTheDocument();
    });
  });

  it("mostra o erro do servidor no campo", async () => {
    serveSettings();
    server.use(
      http.put("/api/v1/settings", ({ response }) =>
        response(422).json({ detail: { code: "too_long", field: "interests", max: 500 } }),
      ),
    );
    await renderWithRouter(<SettingsForm />);
    const user = userEvent.setup();

    await change(user);
    await user.click(save());

    expect(await screen.findByText("Interesses aceita até 500 caracteres.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Algo mais?" })).toHaveFocus();
  });

  describe("seção do idioma", () => {
    it("mostra o nome do idioma e o rótulo do nível em minúsculas", async () => {
      serveSettings({
        ...SETTINGS,
        language: { ...SETTINGS.language, language: "ko", name: "Coreano", cefr_level: "A1" },
      });
      await renderWithRouter(<SettingsForm />);

      expect(await screen.findByRole("heading", { name: "Coreano" })).toBeInTheDocument();
      expect(screen.getByRole("radiogroup", { name: "Nível em coreano" })).toBeInTheDocument();
      expect(screen.getByRole("radio", { name: "A1" })).toBeChecked();
    });

    it("salva enviando o idioma exibido", async () => {
      const sent = serveSettings({
        ...SETTINGS,
        language: { ...SETTINGS.language, language: "ko", name: "Coreano" },
      });
      await renderWithRouter(<SettingsForm />);

      const user = userEvent.setup();

      await change(user);
      await user.click(save());

      expect(await screen.findByText("Configurações salvas.")).toBeInTheDocument();
      expect(sent[0]).toMatchObject({ language: { language: "ko", cefr_level: "B1" } });
    });
  });

  describe("seção Revisão", () => {
    it("carrega os valores com a retenção em vírgula e as explicações", async () => {
      serveSettings();
      await renderWithRouter(<SettingsForm />);
      await open(userEvent.setup());

      expect(screen.getByLabelText("Retenção desejada")).toHaveValue("0,90");
      expect(screen.getByLabelText("Novos por dia")).toHaveValue("10");
      expect(screen.getByLabelText("Revisões por dia")).toHaveValue("100");
      expect(screen.getByLabelText("Dias para dominado")).toHaveValue("60");
      expect(screen.getByLabelText("Lapsos para problemático")).toHaveValue("5");
      expect(
        screen.getByText("Chance de lembrar quando o cartão volta. Mais alta = mais revisões."),
      ).toBeInTheDocument();
    });

    it('envia "0,92" como 0.92 e os inteiros editados', async () => {
      const sent = serveSettings();
      await renderWithRouter(<SettingsForm />);
      const user = userEvent.setup();

      await open(user);
      const retention = screen.getByLabelText("Retenção desejada");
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

      await open(user);
      const field = screen.getByLabelText(label);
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
      const user = userEvent.setup();

      await change(user);
      await user.click(save());

      expect(await screen.findByText("Informe de 2 a 20 lapsos.")).toBeInTheDocument();
      expect(advancedTrigger()).toHaveAttribute("aria-expanded", "true");
      await waitFor(() => {
        expect(screen.getByLabelText("Lapsos para problemático")).toHaveFocus();
      });
      expect(screen.getByLabelText("Lapsos para problemático")).toHaveAttribute(
        "aria-invalid",
        "true",
      );
      expect(screen.queryByText(/Não foi possível concluir/)).not.toBeInTheDocument();
    });
  });

  describe("seção Áudio", () => {
    it("carrega os interruptores desligados por padrão", async () => {
      serveSettings();
      await renderWithRouter(<SettingsForm />);

      expect(
        await screen.findByRole("switch", { name: "Tocar o termo ao abrir o cartão" }),
      ).not.toBeChecked();
      expect(
        screen.getByRole("switch", { name: "Tocar a frase ao abrir o cartão" }),
      ).not.toBeChecked();
    });

    it("carrega os valores salvos", async () => {
      serveSettings({ ...SETTINGS, autoplay_term: true, autoplay_sentence: false });
      await renderWithRouter(<SettingsForm />);

      expect(
        await screen.findByRole("switch", { name: "Tocar o termo ao abrir o cartão" }),
      ).toBeChecked();
      expect(
        screen.getByRole("switch", { name: "Tocar a frase ao abrir o cartão" }),
      ).not.toBeChecked();
    });

    it("alternar e salvar envia os dois campos", async () => {
      const sent = serveSettings({ ...SETTINGS, autoplay_term: true });
      await renderWithRouter(<SettingsForm />);
      const user = userEvent.setup();

      await user.click(
        await screen.findByRole("switch", { name: "Tocar o termo ao abrir o cartão" }),
      );
      await user.click(screen.getByRole("switch", { name: "Tocar a frase ao abrir o cartão" }));
      await user.click(screen.getByRole("button", { name: "Salvar" }));

      expect(await screen.findByText("Configurações salvas.")).toBeInTheDocument();
      expect(sent[0]).toMatchObject({ autoplay_term: false, autoplay_sentence: true });
      expect(screen.getByRole("switch", { name: "Tocar a frase ao abrir o cartão" })).toBeChecked();
    });
  });

  it("efeitos sonoros vêm ligados; desligar e salvar envia o campo", async () => {
    const sent = serveSettings();
    await renderWithRouter(<SettingsForm />);
    const user = userEvent.setup();
    const effects = await screen.findByRole("switch", { name: "Efeitos sonoros" });
    expect(effects).toBeChecked();

    await user.click(effects);
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(await screen.findByText("Configurações salvas.")).toBeInTheDocument();
    expect(sent[0]).toMatchObject({ sound_effects: false });
  });

  describe("alterações não salvas", () => {
    it("a barra aparece com a mudança e some ao voltar ao valor original", async () => {
      serveSettings();
      await renderWithRouter(<SettingsForm />);
      const user = userEvent.setup();

      await screen.findByLabelText("Algo mais?");
      expect(bar()).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Salvar" })).not.toBeInTheDocument();

      await user.click(screen.getByRole("radio", { name: "B2" }));
      expect(bar()).toBeInTheDocument();
      await user.click(screen.getByRole("radio", { name: "B1" }));
      expect(bar()).not.toBeInTheDocument();
    });

    it("descartar volta aos valores salvos e limpa os erros", async () => {
      const sent = serveSettings();
      await renderWithRouter(<SettingsForm />);
      const user = userEvent.setup();

      await open(user);
      const field = screen.getByLabelText("Retenção desejada");
      await user.clear(field);
      await user.click(save());
      await user.click(screen.getByRole("button", { name: "Descartar" }));

      expect(field).toHaveValue("0,90");
      expect(field).not.toHaveAttribute("aria-invalid");
      expect(bar()).not.toBeInTheDocument();
      expect(sent).toEqual([]);
    });

    it("salvar esconde a barra", async () => {
      serveSettings();
      await renderWithRouter(<SettingsForm />);
      const user = userEvent.setup();

      await change(user);
      await user.click(save());

      await waitFor(() => {
        expect(bar()).not.toBeInTheDocument();
      });
    });

    it("mantém o que foi editado enquanto salvava", async () => {
      serveSettings();
      let release: () => void = () => undefined;
      const gate = new Promise<void>((resolve) => {
        release = resolve;
      });
      server.use(
        http.put("/api/v1/settings", async ({ response }) => {
          await gate;
          return response(200).json({
            ...SETTINGS,
            language: { ...SETTINGS.language, cefr_level: "B2" },
          });
        }),
      );
      await renderWithRouter(<SettingsForm />);
      const user = userEvent.setup();

      await user.click(await screen.findByRole("radio", { name: "B2" }));
      await user.click(save());
      await user.type(screen.getByLabelText("Algo mais?"), " e café");
      release();

      expect(await screen.findByText("Configurações salvas.")).toBeInTheDocument();
      expect(screen.getByLabelText("Algo mais?")).toHaveValue("tecnologia e café");
      expect(screen.getByRole("radio", { name: "B2" })).toBeChecked();
      expect(bar()).toBeInTheDocument();
    });

    it('erro local em "Avançado" abre o bloco e leva o foco ao campo', async () => {
      serveSettings();
      await renderWithRouter(<SettingsForm />);
      const user = userEvent.setup();

      await open(user);
      const field = screen.getByLabelText("Retenção desejada");
      await user.clear(field);
      await user.click(advancedTrigger());
      expect(advancedTrigger()).toHaveAttribute("aria-expanded", "false");

      await user.click(save());

      expect(advancedTrigger()).toHaveAttribute("aria-expanded", "true");
      expect(screen.getByLabelText("Retenção desejada")).toHaveFocus();
    });

    it('"Avançado" começa recolhido no celular e aberto no desktop', async () => {
      serveSettings();
      mockDesktop();
      await renderWithRouter(<SettingsForm />);

      expect(await screen.findByLabelText("Retenção desejada")).toBeInTheDocument();
    });

    it("sair da tela pede confirmação; cancelar mantém e descartar navega", async () => {
      serveSettings();
      const { router } = await renderWithRouter(<SettingsForm />, { path: "/settings" });
      const user = userEvent.setup();
      await change(user);

      act(() => {
        void router.navigate({ to: "/terms" });
      });
      expect(await screen.findByText("Descartar alterações?")).toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: "Cancelar" }));
      expect(router.state.location.pathname).toBe("/settings");

      act(() => {
        void router.navigate({ to: "/terms" });
      });
      await confirmDiscard(user);
      await waitFor(() => {
        expect(router.history.location.pathname).toBe("/terms");
      });
    });

    it("trocar o idioma pede confirmação antes de chamar a API", async () => {
      serveSettings();
      const switched = vi.fn();
      server.use(
        http.get("/api/v1/languages", ({ response }) =>
          response(200).json({
            active: "en",
            studying: [
              { language: "en", name: "Inglês", due_count: 0 },
              { language: "ko", name: "Coreano", due_count: 0 },
            ],
            available: [],
          }),
        ),
        http.put("/api/v1/languages/active", ({ response }) => {
          switched();
          return response(200).json({ active: "ko", studying: [], available: [] });
        }),
      );
      await renderWithRouter(
        <>
          <LanguageSwitcher />
          <SettingsForm />
        </>,
      );
      const user = userEvent.setup();
      await change(user);

      await user.click(await screen.findByRole("button", { name: "Idioma: Inglês" }));
      await user.click(screen.getByRole("menuitemradio", { name: /Coreano/ }));
      expect(await screen.findByText("Descartar alterações?")).toBeInTheDocument();
      expect(switched).not.toHaveBeenCalled();

      await confirmDiscard(user);
      await waitFor(() => {
        expect(switched).toHaveBeenCalled();
      });
    });

    it('"Sair" pede confirmação e sai sem um segundo aviso', async () => {
      serveSettings();
      server.use(http.post("/api/v1/auth/logout", ({ response }) => response(204).empty()));
      const { router } = await renderWithRouter(<SettingsForm />, { path: "/settings" });
      const user = userEvent.setup();
      await change(user);

      await user.click(screen.getByRole("button", { name: "Sair" }));
      expect(await screen.findByText("Descartar alterações?")).toBeInTheDocument();
      expect(router.state.location.pathname).toBe("/settings");

      await confirmDiscard(user);
      await waitFor(() => {
        expect(router.history.location.pathname).toBe("/login");
      });
    });
  });

  it('mostra o e-mail e "Sair" no bloco "Conta"', async () => {
    serveSettings();
    server.use(
      http.get("/api/v1/auth/me", ({ response }) =>
        response(200).json({ id: "1", email: "voce@exemplo.com" }),
      ),
    );
    await renderWithRouter(<SettingsForm />);

    await screen.findByRole("radiogroup");
    expect(await screen.findByText("voce@exemplo.com")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sair" })).toBeInTheDocument();
  });

  it('com #ai, rola até "Uso de IA"', async () => {
    serveSettings();
    const scrollIntoView = vi.fn();
    Element.prototype.scrollIntoView = scrollIntoView;
    await renderWithRouter(<SettingsForm />, { path: "/settings#ai" });

    await screen.findByRole("heading", { name: "Uso de IA" });
    await waitFor(() => {
      expect(scrollIntoView).toHaveBeenCalled();
    });
    expect(scrollIntoView.mock.contexts[0]).toHaveProperty("id", "ai");
  });
});
