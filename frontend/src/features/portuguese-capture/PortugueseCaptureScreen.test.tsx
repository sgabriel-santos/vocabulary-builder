import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { delay, HttpResponse } from "msw";

import type { components } from "@/api/schema";
import { languagesQueryOptions } from "@/features/languages/useLanguages";
import { renderApp } from "@/test/app";
import { http } from "@/test/handlers";
import { server } from "@/test/server";
import { mockDesktop } from "@/test/viewport";

type Suggestion = components["schemas"]["SuggestionResponse"];
type Body = components["schemas"]["SuggestionsResponse"];
type SaveBody = components["schemas"]["SaveFromPortugueseResponse"];

const TERM_ID = "01900000-0000-7000-8000-000000000001";

function suggestion(over: Partial<Suggestion> = {}): Suggestion {
  return {
    expression: "sleeve",
    explanation_pt: "A parte da roupa que cobre o braço.",
    distinction_pt: null,
    romanization: null,
    speech_level: null,
    existing_term: null,
    ...over,
  };
}

const MANGA = [
  suggestion({ expression: "mango", distinction_pt: "A fruta", explanation_pt: null }),
  suggestion({ distinction_pt: "A parte da roupa" }),
];

function languagesBody(active: "en" | "ko") {
  return {
    active,
    studying: [
      { language: "en" as const, name: "Inglês", due_count: 0 },
      { language: "ko" as const, name: "Coreano", due_count: 0 },
    ],
    available: [],
  };
}

function setup({ active = "en" }: { active?: "en" | "ko" } = {}) {
  server.use(
    http.get("/api/v1/auth/me", ({ response }) =>
      response(200).json({ id: "u1", email: "dev@example.com" }),
    ),
    http.get("/api/v1/languages", ({ response }) => response(200).json(languagesBody(active))),
  );
}

function answer(body: Partial<Body> = {}) {
  const requests: components["schemas"]["SuggestionRequest"][] = [];
  server.use(
    http.post("/api/v1/terms/suggestions", async ({ request, response }) => {
      requests.push(await request.json());
      return response(200).json({
        language: "en",
        outcome: "suggestions",
        suggestions: [suggestion()],
        ...body,
      });
    }),
  );
  return requests;
}

function saving(over: Partial<SaveBody> = {}) {
  const requests: components["schemas"]["SaveFromPortugueseRequest"][] = [];
  server.use(
    http.post("/api/v1/terms/from-portuguese", async ({ request, response }) => {
      requests.push(await request.json());
      return response(200).json({
        created: true,
        term: { id: TERM_ID, text: "sleeve" },
        language: "en",
        active_language: "en",
        ...over,
      });
    }),
  );
  return requests;
}

async function open(path = "/capture/portuguese") {
  const user = userEvent.setup();
  const app = renderApp(path);
  const field = await screen.findByLabelText("O que você quer dizer?", undefined, {
    timeout: 10_000,
  });
  // O botão só habilita depois que os idiomas carregam.
  await waitFor(() => {
    expect(app.queryClient.isFetching()).toBe(0);
  });
  return { user, field, ...app };
}

const searchButton = () => screen.getByRole("button", { name: "Ver como se diz" });

describe("Escreva em português: busca", () => {
  it("mostra os balões com o exemplo e depois o texto digitado", async () => {
    setup({ active: "ko" });
    const { user, field } = await open();

    expect(field).toHaveFocus();
    expect(field).toHaveAttribute("maxlength", "100");
    expect(screen.getByText("olá")).toBeInTheDocument();
    expect(screen.getByText("Escreva uma palavra ou expressão curta")).toBeInTheDocument();
    expect(searchButton()).toBeDisabled();

    await user.type(field, "bom dia");

    expect(screen.getByText("bom dia")).toBeInTheDocument();
    expect(screen.getByText("Descubra como se diz em coreano")).toBeInTheDocument();
    expect(searchButton()).toBeEnabled();
    expect(screen.getByTestId("answer-balloon")).toHaveTextContent("?");
  });

  it("enquanto busca, desativa o campo e anima só com movimento permitido", async () => {
    setup();
    server.use(
      http.post("/api/v1/terms/suggestions", async ({ response }) => {
        await delay("infinite");
        return response.untyped(Response.error());
      }),
    );
    const { user, field } = await open();

    await user.type(field, "manga{Enter}");

    expect(await screen.findByRole("button", { name: "Procurando…" })).toBeDisabled();
    expect(field).toBeDisabled();
    expect(screen.getByText("Procurando como se diz em inglês…")).toHaveAttribute("role", "status");
    const balloon = screen.getByTestId("answer-balloon");
    expect(balloon).toHaveClass("motion-safe:animate-balloon-float");
    expect(balloon.children).toHaveLength(3);
    expect(balloon.firstChild).toHaveClass("motion-safe:animate-typing-dot");
  });

  it("sair da tela durante a busca descarta a resposta sem erro", async () => {
    setup();
    const releases: (() => void)[] = [];
    server.use(
      http.post("/api/v1/terms/suggestions", async ({ response }) => {
        await new Promise<void>((resolve) => {
          releases.push(resolve);
        });
        return response(200).json({
          language: "en",
          outcome: "suggestions",
          suggestions: [suggestion()],
        });
      }),
    );
    const { user, field, history, queryClient } = await open();
    await user.type(field, "manga{Enter}");
    await screen.findByRole("button", { name: "Procurando…" });
    const search = queryClient.getMutationCache().getAll()[0];

    await user.click(screen.getByRole("link", { name: "Voltar" }));
    expect(await screen.findByLabelText("Termo")).toHaveValue("");
    expect(search?.state.status).toBe("pending");
    releases.forEach((release) => {
      release();
    });

    await waitFor(() => {
      expect(search?.state.status).toBe("success");
    });
    expect(history.location.pathname).toBe("/capture");
    expect(screen.getByLabelText("Termo")).toHaveValue("");
    expect(screen.queryByText("sleeve")).not.toBeInTheDocument();
    expect(document.querySelector("[data-sonner-toast]")).toBeNull();
  });

  it("enquanto o idioma não é conhecido, a legenda não aparece cortada", async () => {
    setup();
    server.use(
      http.get("/api/v1/languages", async ({ response }) => {
        await delay("infinite");
        return response.untyped(Response.error());
      }),
    );
    renderApp("/capture/portuguese");
    const user = userEvent.setup();
    const field = await screen.findByLabelText("O que você quer dizer?", undefined, {
      timeout: 10_000,
    });

    await user.type(field, "manga");

    expect(screen.getByText("Escreva uma palavra ou expressão curta")).toBeInTheDocument();
    expect(screen.queryByText(/Descubra como se diz/)).not.toBeInTheDocument();
    expect(searchButton()).toBeDisabled();
  });

  it("não envia o Enter que confirma a composição (IME) nem texto só de espaços", async () => {
    setup();
    const requests = answer();
    const { user, field } = await open();

    await user.type(field, "   {Enter}");
    await user.type(field, "oi");

    expect(fireEvent.keyDown(field, { key: "Enter", isComposing: true })).toBe(false);
    expect(requests).toHaveLength(0);
  });

  it("texto sem letra nem número é respondido sem chamar a API", async () => {
    setup();
    const requests = answer();
    const { user, field } = await open();

    await user.type(field, "?!{Enter}");

    expect(screen.getByText("Não achei uma expressão para isso.")).toBeInTheDocument();
    expect(requests).toHaveLength(0);
    await user.type(field, "a");
    expect(screen.queryByText("Não achei uma expressão para isso.")).not.toBeInTheDocument();
  });

  it("resposta única em coreano tem romanização e nível de fala, e recebe o foco", async () => {
    setup({ active: "ko" });
    const requests = answer({
      language: "ko",
      suggestions: [
        suggestion({
          expression: "안녕하세요",
          explanation_pt: "Cumprimento a qualquer hora.",
          romanization: "annyeonghaseyo",
          speech_level: "polite",
        }),
      ],
    });
    const { user, field } = await open();

    await user.type(field, "bom dia");
    await user.click(searchButton());

    expect(await screen.findByRole("heading", { name: "Em coreano" })).toBeInTheDocument();
    expect(requests).toEqual([{ language: "ko", text: "bom dia" }]);
    expect(screen.getByText("annyeonghaseyo")).toBeInTheDocument();
    expect(screen.getByText("Polido (존댓말)")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Salvar 안녕하세요" })).toBeInTheDocument();
    expect(screen.queryByRole("radio")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Ver como se diz" })).not.toBeInTheDocument();
    expect(field).not.toHaveFocus();
    expect(document.activeElement).toContainElement(screen.getByText("annyeonghaseyo"));
  });

  it("opções: a primeira vem marcada, o teclado troca e Ver termo segue a marcada", async () => {
    setup();
    answer({
      suggestions: [
        MANGA[0] ?? suggestion(),
        suggestion({
          distinction_pt: "A parte da roupa",
          existing_term: { id: TERM_ID, text: "sleeve" },
        }),
      ],
    });
    const { user, field, history } = await open();

    await user.type(field, "manga{Enter}");

    expect(await screen.findByRole("radiogroup", { name: "Qual você quer dizer?" })).toBeVisible();
    const [mango, sleeve] = screen.getAllByRole("radio");
    expect(mango).toBeChecked();
    expect(screen.getByRole("button", { name: "Salvar mango" })).toBeInTheDocument();
    expect(screen.getByText("Você já tem este termo")).toBeInTheDocument();

    mango?.focus();
    await user.keyboard("{ArrowDown}");

    expect(sleeve).toBeChecked();
    await user.click(screen.getByRole("button", { name: "Ver termo" }));
    await waitFor(() => {
      expect(history.location.pathname).toBe(`/terms/${TERM_ID}`);
    });
  });

  it("alterar o texto descarta a resposta", async () => {
    setup();
    answer({ suggestions: MANGA });
    const { user, field } = await open();
    await user.type(field, "manga{Enter}");
    await screen.findByRole("radiogroup");

    await user.type(field, "s");

    expect(screen.queryByRole("radiogroup")).not.toBeInTheDocument();
    expect(screen.getByText("Descubra como se diz em inglês")).toBeInTheDocument();
    expect(searchButton()).toBeEnabled();
  });

  it.each([
    [
      "unrecognized" as const,
      "Não achei uma expressão para isso.",
      "Confira se está escrito certo ou tente com outras palavras.",
    ],
    [
      "full_sentence" as const,
      "Isso parece uma frase inteira.",
      "Escreva só a palavra ou expressão que você quer aprender.",
    ],
  ])("sem sugestão (%s)", async (outcome, title, description) => {
    setup();
    answer({ outcome, suggestions: [] });
    const { user, field } = await open();

    await user.type(field, "xptz{Enter}");

    expect(await screen.findByText(title)).toBeInTheDocument();
    expect(screen.getByText(description)).toBeInTheDocument();
    expect(searchButton()).toBeEnabled();
  });

  it("falha: mantém o texto e tenta de novo", async () => {
    setup();
    server.use(
      http.post("/api/v1/terms/suggestions", ({ response }) =>
        response.untyped(
          HttpResponse.json({ detail: { code: "suggestion_unavailable" } }, { status: 503 }),
        ),
      ),
    );
    const { user, field } = await open();
    await user.type(field, "manga{Enter}");

    expect(await screen.findByText("Não deu para procurar agora.")).toBeInTheDocument();
    expect(screen.getByText("Seu texto continua aqui. Tente de novo.")).toBeInTheDocument();
    expect(field).toHaveValue("manga");

    answer();
    await user.click(screen.getByRole("button", { name: "Tentar de novo" }));

    expect(await screen.findByRole("button", { name: "Salvar sleeve" })).toBeInTheDocument();
  });

  it.each([
    [
      "daily_limit_reached",
      "Você atingiu o limite diário de uso da IA.",
      "Escrever em português volta amanhã. Você ainda pode adicionar termos em coreano.",
    ],
    [
      "ai_paused",
      "A IA está em pausa por enquanto.",
      "Você ainda pode adicionar termos em coreano.",
    ],
  ])("limite (%s)", async (code, title, description) => {
    setup({ active: "ko" });
    server.use(
      http.post("/api/v1/terms/suggestions", ({ response }) =>
        response.untyped(HttpResponse.json({ detail: { code } }, { status: 409 })),
      ),
    );
    const { user, field } = await open();
    await user.type(field, "manga{Enter}");

    expect(await screen.findByText(title)).toBeInTheDocument();
    expect(screen.getByText(description)).toBeInTheDocument();
    expect(searchButton()).toBeDisabled();
  });
});

describe("Escreva em português: salvar", () => {
  it("o link da captura leva à tela", async () => {
    setup();
    const { history } = renderApp("/capture");
    const user = userEvent.setup();

    await user.click(
      await screen.findByRole(
        "link",
        { name: "Não sabe escrever? Escreva em português" },
        { timeout: 10_000 },
      ),
    );

    expect(await screen.findByLabelText("O que você quer dizer?")).toBeInTheDocument();
    expect(history.location.pathname).toBe("/capture/portuguese");
  });

  it("salva a opção marcada uma vez só, volta à captura vazia e avisa", async () => {
    setup();
    answer({ suggestions: MANGA });
    const requests = saving();
    // Entra pela captura: sem o `replace`, sobraria a tela da sugestão no histórico.
    const { history, queryClient } = renderApp("/capture");
    const user = userEvent.setup();
    await user.click(
      await screen.findByRole(
        "link",
        { name: "Não sabe escrever? Escreva em português" },
        { timeout: 10_000 },
      ),
    );
    const field = await screen.findByLabelText("O que você quer dizer?");
    await waitFor(() => {
      expect(queryClient.isFetching()).toBe(0);
    });
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    await user.type(field, "manga{Enter}");
    await user.click(await screen.findByRole("radio", { name: /sleeve/ }));

    await user.dblClick(screen.getByRole("button", { name: "Salvar sleeve" }));

    expect(await screen.findByText("sleeve salvo")).toBeInTheDocument();
    expect(requests).toEqual([
      { language: "en", term: "sleeve", source_text: "manga", distinction: "A parte da roupa" },
    ]);
    expect(await screen.findByLabelText("Termo")).toHaveValue("");
    expect(history.location.pathname).toBe("/capture");
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["get", "/api/v1/terms"] });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["get", "/api/v1/terms/counts"] });
    expect(screen.queryByText(/Salvo em/)).not.toBeInTheDocument();

    // A tela foi substituída no histórico: voltar não reabre a sugestão salva.
    expect(history.length).toBe(2);
    history.back();
    expect(history.location.pathname).toBe("/capture");
  });

  it("termo que já existia e idioma trocado em outro aparelho", async () => {
    setup();
    answer();
    const requests = saving({ created: false, active_language: "ko" });
    const { user, field, history, queryClient } = await open();
    await user.type(field, "manga{Enter}");
    const save = await screen.findByRole("button", { name: "Salvar sleeve" });
    // Outro aparelho troca o idioma e o cache já sabe: vale o idioma da busca (RN-007).
    queryClient.setQueryData(languagesQueryOptions().queryKey, languagesBody("ko"));
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");

    await user.click(save);

    expect(await screen.findByText("Você já tinha o termo sleeve")).toBeInTheDocument();
    expect(requests).toMatchObject([{ language: "en" }]);
    expect(screen.getByText("Salvo em Inglês.")).toBeInTheDocument();
    expect(invalidate).toHaveBeenCalledWith({ queryKey: languagesQueryOptions().queryKey });
    const toast = screen.getByText("Você já tinha o termo sleeve").closest("li");
    await user.click(within(toast as HTMLElement).getByRole("button", { name: "Ver termo" }));
    await waitFor(() => {
      expect(history.location.pathname).toBe(`/terms/${TERM_ID}`);
    });
  });

  it("erro ao salvar mantém a sugestão na tela", async () => {
    mockDesktop();
    setup();
    answer();
    server.use(
      http.post("/api/v1/terms/from-portuguese", ({ response }) =>
        response.untyped(
          HttpResponse.json({ detail: { code: "language_not_studied" } }, { status: 422 }),
        ),
      ),
    );
    const { user, field, history } = await open();
    await user.type(field, "manga{Enter}");

    await user.click(await screen.findByRole("button", { name: "Salvar sleeve" }));

    expect(await screen.findByText("Este idioma não está no seu perfil.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Salvar sleeve" })).toBeEnabled();
    expect(history.location.pathname).toBe("/capture/portuguese");
  });
});
