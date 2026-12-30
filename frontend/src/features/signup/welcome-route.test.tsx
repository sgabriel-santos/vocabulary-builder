import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderApp } from "@/test/app";
import { defaultSettings, http } from "@/test/handlers";
import { server } from "@/test/server";

function signedIn(language: "en" | "ko" = "en") {
  const saved: unknown[] = [];
  server.use(
    http.get("/api/v1/auth/me", ({ response }) =>
      response(200).json({ id: "u1", email: "dev@example.com" }),
    ),
    http.get("/api/v1/languages", ({ response }) =>
      response(200).json({
        active: language,
        studying: [{ language, name: language === "en" ? "Inglês" : "Coreano", due_count: 0 }],
        available: [],
      }),
    ),
    http.put("/api/v1/settings/interests", async ({ request, response }) => {
      saved.push(await request.json());
      return response(204).empty();
    }),
  );
  return saved;
}

const button = (name: string) => screen.findByRole("button", { name });

describe("rota /welcome", () => {
  it("é o passo 3, sem a navegação do app", async () => {
    signedIn();
    renderApp("/welcome");

    expect(await screen.findByRole("heading", { name: "Do que você gosta?" })).toBeInTheDocument();
    expect(screen.getByText("Passo 3 de 3")).toBeInTheDocument();
    expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
  });

  it.each(["Pular", "Continuar"])(
    "%s sem nada escolhido vai à tela final sem chamar a API",
    async (name) => {
      const saved = signedIn();
      const user = userEvent.setup();
      renderApp("/welcome");

      await user.click(await button(name));

      expect(
        await screen.findByRole("heading", { name: "Sua conta está pronta" }),
      ).toBeInTheDocument();
      expect(saved).toEqual([]);
    },
  );

  it("Pular não grava o que foi escolhido", async () => {
    const saved = signedIn();
    const user = userEvent.setup();
    renderApp("/welcome");

    await user.click(await button("Viagens"));
    await user.click(await button("Pular"));

    expect(
      await screen.findByRole("heading", { name: "Sua conta está pronta" }),
    ).toBeInTheDocument();
    expect(saved).toEqual([]);
  });

  it("Continuar grava os temas e o texto e vai à tela final", async () => {
    const saved = signedIn();
    const user = userEvent.setup();
    renderApp("/welcome");

    await user.click(await button("Viagens"));
    await user.type(screen.getByLabelText("Algo mais?"), "Fórmula 1");
    await user.click(await button("Continuar"));

    expect(
      await screen.findByRole("heading", { name: "Sua conta está pronta" }),
    ).toBeInTheDocument();
    expect(saved).toEqual([{ topics: ["travel"], text: "Fórmula 1" }]);
  });

  it("parte dos interesses que a conta já tem", async () => {
    const saved = signedIn();
    server.use(
      http.get("/api/v1/settings", ({ response }) =>
        response(200).json({
          ...defaultSettings(),
          interests: "Fórmula 1",
          interest_topics: ["music"],
        }),
      ),
    );
    const user = userEvent.setup();
    renderApp("/welcome");

    await user.click(await button("Viagens"));
    expect(screen.getByLabelText("Algo mais?")).toHaveValue("Fórmula 1");
    await user.click(await button("Continuar"));

    await vi.waitFor(() => {
      expect(saved).toHaveLength(1);
    });
    const [body] = saved as { topics: string[]; text: string }[];
    expect(body?.topics.toSorted()).toEqual(["music", "travel"]);
    expect(body?.text).toBe("Fórmula 1");
  });

  it("não deixa pular enquanto grava", async () => {
    signedIn();
    let finish = (): void => undefined;
    const held = new Promise<void>((resolve) => {
      finish = resolve;
    });
    server.use(
      http.put("/api/v1/settings/interests", async ({ response }) => {
        await held;
        return response(204).empty();
      }),
    );
    const user = userEvent.setup();
    renderApp("/welcome");

    await user.click(await button("Viagens"));
    await user.click(await button("Continuar"));
    await vi.waitFor(() => {
      expect(screen.getByRole("button", { name: "Pular" })).toBeDisabled();
    });
    finish();

    expect(
      await screen.findByRole("heading", { name: "Sua conta está pronta" }),
    ).toBeInTheDocument();
  });

  it("falha ao gravar mantém a tela, com o aviso", async () => {
    signedIn();
    server.use(
      http.put("/api/v1/settings/interests", ({ response }) =>
        response.untyped(new Response(null, { status: 500 })),
      ),
    );
    const user = userEvent.setup();
    const { history } = renderApp("/welcome");

    await user.click(await button("Música"));
    await user.click(await button("Continuar"));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível salvar os interesses",
    );
    expect(history.location.pathname).toBe("/welcome");
    expect(await button("Música")).toHaveAttribute("aria-pressed", "true");
  });

  it.each([
    ["en", "look forward to"],
    ["ko", "기대돼요"],
  ] as const)("mostra os exemplos no idioma ativo (%s)", async (language, term) => {
    signedIn(language);
    const user = userEvent.setup();
    renderApp("/welcome");

    await user.click(await button("Saiba mais"));

    const dialog = await screen.findByRole("dialog", { name: "O que os interesses mudam" });
    const marks = dialog.querySelectorAll("mark");
    expect(marks).toHaveLength(2);
    for (const mark of marks) {
      expect(mark).toHaveTextContent(term);
      expect(mark.parentElement).toHaveAttribute("lang", language);
    }
  });

  it.each(["Entendi", "Esc", "toque fora"])(
    "o painel fecha com %s e devolve o foco",
    async (way) => {
      signedIn();
      const user = userEvent.setup();
      renderApp("/welcome");
      const trigger = await button("Saiba mais");
      await user.click(trigger);
      await screen.findByRole("dialog");

      if (way === "Entendi") await user.click(await button("Entendi"));
      else if (way === "Esc") await user.keyboard("{Escape}");
      else {
        const overlay = document.querySelector('[data-slot="dialog-overlay"]');
        if (!overlay) throw new Error("sem o fundo");
        await user.click(overlay);
      }

      await vi.waitFor(() => {
        expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
      });
      await vi.waitFor(() => {
        expect(trigger).toHaveFocus();
      });
    },
  );

  it.each([
    ["en", "Welcome!", "Agora é só anotar o que você quer aprender em inglês."],
    ["ko", "환영해요!", "Agora é só anotar o que você quer aprender em coreano."],
  ] as const)("a tela final saúda no idioma do curso (%s)", async (language, hello, course) => {
    signedIn(language);
    const user = userEvent.setup();
    const { history } = renderApp("/welcome");

    await user.click(await button("Pular"));

    expect(await screen.findByText(hello)).toHaveAttribute("lang", language);
    expect(screen.getByText("Boas-vindas!")).toBeInTheDocument();
    expect(screen.getByText(course)).toBeInTheDocument();
    expect(screen.queryByText("Passo 3 de 3")).not.toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: "Começar" }));
    await vi.waitFor(() => {
      expect(history.location.pathname).toBe("/");
    });
  });

  it("a tela final abre mesmo sem saber o idioma", async () => {
    signedIn();
    server.use(
      http.get("/api/v1/languages", ({ response }) =>
        response.untyped(new Response(null, { status: 500 })),
      ),
    );
    renderApp("/welcome?done=true");

    expect(
      await screen.findByRole("heading", { name: "Sua conta está pronta" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Começar" })).toBeInTheDocument();
  });

  it("sem sessão, vai ao login", async () => {
    const { history } = renderApp("/welcome");

    await vi.waitFor(() => {
      expect(history.location.pathname).toBe("/login");
    });
    expect(history.location.search).toContain("redirect=%2Fwelcome");
  });
});
