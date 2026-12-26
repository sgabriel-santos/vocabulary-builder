import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { emptySummary, http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { LanguageSwitcher } from "./LanguageSwitcher";

function languages(overrides: Record<string, unknown> = {}) {
  return {
    active: "en",
    studying: [
      { language: "en", name: "Inglês", due_count: 12 },
      { language: "ko", name: "Coreano", due_count: 0 },
    ],
    available: [],
    ...overrides,
  };
}

function useLanguages(body: unknown) {
  server.use(http.get("/api/v1/languages", ({ response }) => response(200).json(body as never)));
}

describe("LanguageSwitcher", () => {
  it("mostra o idioma ativo e, no menu, os contadores só quando há cartões", async () => {
    useLanguages(languages());
    await renderWithRouter(<LanguageSwitcher />);
    const user = userEvent.setup();

    const button = await screen.findByRole("button", { name: "Idioma: Inglês" });
    // Bandeira e seta.
    expect(button.querySelectorAll("svg")).toHaveLength(2);
    await user.click(button);

    expect(screen.getByLabelText("12 cartões para revisar hoje")).toBeInTheDocument();
    expect(screen.getAllByRole("menuitemradio")).toHaveLength(2);
    expect(screen.queryByLabelText(/0 cartões/)).not.toBeInTheDocument();
  });

  it("escolher outro idioma chama PUT /languages/active e refaz as consultas", async () => {
    let sent: unknown;
    let sessionRequests = 0;
    let active = "en";
    server.use(
      http.get("/api/v1/languages", ({ response }) =>
        response(200).json(languages({ active }) as never),
      ),
      http.get("/api/v1/review/session", ({ response }) => {
        sessionRequests++;
        return response(200).json({ summary: emptySummary(), card: null, upcoming_audio: [] });
      }),
      http.put("/api/v1/languages/active", async ({ request, response }) => {
        sent = await request.json();
        active = "ko";
        return response(200).json(languages({ active: "ko" }) as never);
      }),
    );
    await renderWithRouter(<LanguageSwitcherWithSession />);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(sessionRequests).toBe(1);
    });
    await user.click(await screen.findByRole("button", { name: "Idioma: Inglês" }));
    await user.click(screen.getByRole("menuitemradio", { name: /Coreano/ }));

    await waitFor(() => {
      expect(sent).toEqual({ language: "ko" });
    });
    expect(await screen.findByRole("button", { name: "Idioma: Coreano" })).toBeInTheDocument();
    await waitFor(() => {
      expect(sessionRequests).toBe(2);
    });
  });

  it("em um termo, trocar de idioma leva para a lista", async () => {
    useLanguages(languages());
    server.use(
      http.put("/api/v1/languages/active", ({ response }) =>
        response(200).json(languages({ active: "ko" }) as never),
      ),
    );
    const router = await renderWithRouter(<LanguageSwitcher />, { path: "/terms/abc" });
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Idioma: Inglês" }));
    await user.click(screen.getByRole("menuitemradio", { name: /Coreano/ }));

    await waitFor(() => {
      expect(router.router.state.location.pathname).toBe("/terms");
    });
  });

  it("só oferece 'Estudar outro idioma' quando há idiomas disponíveis", async () => {
    useLanguages(languages());
    await renderWithRouter(<LanguageSwitcher />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Idioma: Inglês" }));

    expect(
      screen.queryByRole("menuitem", { name: "Estudar outro idioma" }),
    ).not.toBeInTheDocument();
  });

  it("o diálogo envia o nível A1 por padrão e mostra o erro 409", async () => {
    let sent: unknown;
    useLanguages(
      languages({
        studying: [{ language: "en", name: "Inglês", due_count: 0 }],
        available: [{ language: "ko", name: "Coreano" }],
      }),
    );
    server.use(
      http.post("/api/v1/languages", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ detail: { code: "language_already_studied" } }, { status: 409 });
      }),
    );
    await renderWithRouter(<LanguageSwitcher />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Idioma: Inglês" }));
    await user.click(screen.getByRole("menuitem", { name: "Estudar outro idioma" }));
    expect(screen.getByLabelText("Nível em coreano")).toHaveValue("A1");
    await user.click(screen.getByRole("button", { name: "Começar" }));

    expect(await screen.findByText("Você já estuda este idioma.")).toBeInTheDocument();
    expect(sent).toEqual({ language: "ko", cefr_level: "A1" });
  });
});

import { useQuery } from "@tanstack/react-query";

import { reviewSessionQueryOptions } from "@/features/review/session-query";

function LanguageSwitcherWithSession() {
  useQuery(reviewSessionQueryOptions());
  return <LanguageSwitcher />;
}
