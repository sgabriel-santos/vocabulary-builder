import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { leavePage } from "@/lib/leave-page";
import { renderApp } from "@/test/app";
import { apiError, http } from "@/test/handlers";
import { server } from "@/test/server";

vi.mock("@/lib/leave-page", () => ({ leavePage: vi.fn() }));

const TOKEN = "a".repeat(43);
const PATH = `/invite/${TOKEN}`;

const button = (name: string) => screen.findByRole("button", { name });
const heading = (name: string) => screen.findByRole("heading", { name });
const radio = (name: RegExp) => screen.findByRole("radio", { name });

function code(status: 404 | 409 | 422, value: string) {
  return new Response(JSON.stringify({ detail: { code: value } }), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

/** Liga a sessão quando a conta é criada e anota o que saiu do navegador. */
function api() {
  const sent: { path: string; body: unknown }[] = [];
  let signedIn = false;
  const record = async (request: Request) => {
    sent.push({ path: new URL(request.url).pathname, body: await request.json() });
  };
  server.use(
    http.get("/api/v1/auth/me", ({ response }) =>
      signedIn
        ? response(200).json({ id: "u1", email: "ana@example.com" })
        : response.untyped(new Response(null, { status: 401 })),
    ),
    http.get("/api/v1/languages", ({ response }) =>
      response(200).json({
        active: "en",
        studying: [{ language: "en", name: "Inglês", due_count: 0 }],
        available: [],
      }),
    ),
    http.post("/api/v1/signup/email-check", async ({ request, response }) => {
      await record(request);
      return response(204).empty();
    }),
    http.post("/api/v1/signup", async ({ request, response }) => {
      await record(request);
      signedIn = true;
      return response(204).empty();
    }),
    http.post("/api/v1/auth/google/signup", async ({ request, response }) => {
      await record(request);
      signedIn = true;
      return response(204).empty();
    }),
  );
  return sent;
}

function signedInSession() {
  server.use(
    http.get("/api/v1/auth/me", ({ response }) =>
      response(200).json({ id: "u1", email: "dev@example.com" }),
    ),
  );
}

function invalidInvite() {
  server.use(
    http.post("/api/v1/invites/check", ({ response }) =>
      response.untyped(code(404, "invite_invalid")),
    ),
  );
}

function googleIdentity(step: "signup" | "link" = "signup") {
  server.use(
    http.get("/api/v1/auth/google/pending", ({ response }) =>
      response(200).json({ step, email: "ana@gmail.com" }),
    ),
  );
}

async function fillAccount(
  user: ReturnType<typeof userEvent.setup>,
  { email = "ana@example.com", password = "senha-segura" } = {},
) {
  await user.type(await screen.findByLabelText("E-mail"), email);
  await user.type(screen.getByLabelText("Senha"), password);
  await user.click(await button("Continuar"));
}

describe("rota /invite/$token", () => {
  it("convite válido abre o passo 1, sem o botão do Google quando desligado", async () => {
    api();
    renderApp(PATH);

    expect(await heading("Criar conta")).toBeInTheDocument();
    expect(screen.getByText("Passo 1 de 3")).toBeInTheDocument();
    expect(screen.getByText("8 caracteres ou mais.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Google/ })).not.toBeInTheDocument();
    expect(screen.queryByText("ou com e-mail e senha")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Entrar" })).toHaveAttribute("href", "/login");
  });

  it.each([
    ["sem sessão", false],
    ["com sessão", true],
  ])("convite inválido, %s", async (_name, withSession) => {
    invalidInvite();
    if (withSession) signedInSession();
    renderApp(PATH);

    expect(await heading("Este convite não vale mais")).toBeInTheDocument();
    expect(screen.getByText("Peça um novo a quem convidou você.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Já tenho conta" })).toHaveAttribute("href", "/login");
  });

  it("convite válido com sessão aberta: já tem uma conta", async () => {
    signedInSession();
    renderApp(PATH);

    expect(await heading("Você já tem uma conta")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ir para o início" })).toHaveAttribute("href", "/");
  });

  it("falha de rede não vira convite inválido e permite tentar de novo", async () => {
    server.use(
      http.post("/api/v1/invites/check", ({ response }) => response.untyped(Response.error())),
    );
    const user = userEvent.setup();
    renderApp(PATH);

    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar");
    expect(screen.queryByText("Este convite não vale mais")).not.toBeInTheDocument();

    server.use(http.post("/api/v1/invites/check", ({ response }) => response(204).empty()));
    await user.click(await button("Tentar de novo"));
    expect(await heading("Criar conta")).toBeInTheDocument();
  });

  it("e-mail usado e senha curta aparecem juntos", async () => {
    api();
    server.use(
      http.post("/api/v1/signup/email-check", ({ response }) =>
        response.untyped(code(409, "email_taken")),
      ),
    );
    const user = userEvent.setup();
    const { history } = renderApp(PATH);

    await fillAccount(user, { password: "curta" });

    expect(await screen.findByText(/Este e-mail já tem uma conta/)).toBeInTheDocument();
    expect(screen.getByText("Use 8 caracteres ou mais.")).toBeInTheDocument();
    expect(screen.queryByText("8 caracteres ou mais.")).not.toBeInTheDocument();
    expect(history.location.search).toBe("");
  });

  it("e-mail recusado pelo servidor", async () => {
    api();
    server.use(
      http.post("/api/v1/signup/email-check", ({ response }) =>
        response.untyped(code(422, "invalid_email")),
      ),
    );
    const user = userEvent.setup();
    renderApp(PATH);

    await fillAccount(user);

    expect(await screen.findByText("Confira o e-mail.")).toBeInTheDocument();
  });

  it("o passo 1 não envia nem guarda a senha, e voltar mantém o e-mail", async () => {
    const sent = api();
    const user = userEvent.setup();
    const { history } = renderApp(PATH);

    await fillAccount(user);

    expect(await heading("O que você vai estudar?")).toBeInTheDocument();
    expect(history.location.search).toBe("?step=2");
    expect(sent).toEqual([
      {
        path: "/api/v1/signup/email-check",
        body: { invite_token: TOKEN, email: "ana@example.com" },
      },
    ]);
    expect(
      JSON.stringify([Object.entries(sessionStorage), Object.entries(localStorage)]),
    ).not.toContain("senha-segura");
    expect(history.location.href).not.toContain("senha-segura");

    history.back();

    expect(await screen.findByLabelText("E-mail")).toHaveValue("ana@example.com");
  });

  it("cria a conta com idioma, nível e fuso, e vai para o passo 3", async () => {
    const sent = api();
    const user = userEvent.setup();
    const { history } = renderApp(PATH);
    await fillAccount(user);

    expect(await radio(/Inglês/)).toBeChecked();
    expect(await radio(/A1/)).toBeChecked();
    await user.click(await radio(/Coreano/));
    await user.click(await radio(/B1/));
    await user.dblClick(await button("Criar conta"));

    expect(await heading("Do que você gosta?")).toBeInTheDocument();
    expect(history.location.pathname).toBe("/welcome");
    expect(sent.filter(({ path }) => path === "/api/v1/signup")).toEqual([
      {
        path: "/api/v1/signup",
        body: {
          invite_token: TOKEN,
          email: "ana@example.com",
          password: "senha-segura",
          language: "ko",
          cefr_level: "B1",
          time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone,
        },
      },
    ]);
  });

  it("o painel do nível acompanha o idioma escolhido", async () => {
    api();
    const user = userEvent.setup();
    renderApp(PATH);
    await fillAccount(user);

    await user.click(await radio(/Coreano/));
    await user.click(await button("Saiba mais"));

    const dialog = await screen.findByRole("dialog", { name: "O que o nível muda" });
    expect(dialog).toHaveTextContent("mais avançado é o vocabulário das frases");
    for (const mark of dialog.querySelectorAll("mark")) {
      expect(mark).toHaveTextContent("기대돼요");
      expect(mark.parentElement).toHaveAttribute("lang", "ko");
    }
  });

  it.each([
    [404, "invite_invalid", "Este convite não vale mais", undefined],
    [409, "email_taken", "Criar conta", "Este e-mail já tem uma conta."],
  ] as const)("ao criar, %s %s", async (status, value, title, message) => {
    api();
    server.use(
      http.post("/api/v1/signup", ({ response }) => response.untyped(code(status, value))),
    );
    const user = userEvent.setup();
    renderApp(PATH);
    await fillAccount(user);

    await user.click(await button("Criar conta"));

    expect(await heading(title)).toBeInTheDocument();
    if (message) expect(await screen.findByText(new RegExp(message))).toBeInTheDocument();
  });

  it("outro erro ao criar mantém os dados, com o aviso", async () => {
    api();
    server.use(
      http.post("/api/v1/signup", ({ response }) =>
        response.untyped(new Response(null, { status: 500 })),
      ),
    );
    const user = userEvent.setup();
    renderApp(PATH);
    await fillAccount(user);
    await user.click(await radio(/C1/));

    await user.click(await button("Criar conta"));

    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível criar a conta");
    expect(await radio(/C1/)).toBeChecked();
    expect(await button("Criar conta")).toBeEnabled();
  });

  it("recarregar em ?step=2 sem dados mostra o passo 1", async () => {
    api();
    const { history } = renderApp(`${PATH}?step=2`);

    expect(await heading("Criar conta")).toBeInTheDocument();
    await vi.waitFor(() => {
      expect(history.location.search).toBe("");
    });
  });

  it("o botão do Google leva o convite", async () => {
    api();
    const bodies: unknown[] = [];
    server.use(
      http.get("/api/v1/auth/options", ({ response }) => response(200).json({ google: true })),
      http.post("/api/v1/auth/google/start", async ({ request, response }) => {
        bodies.push(await request.json());
        return response(200).json({ authorization_url: "https://accounts.google.com/x" });
      }),
    );
    const user = userEvent.setup();
    renderApp(PATH);

    await user.click(await button("Continuar com o Google"));

    await vi.waitFor(() => {
      expect(leavePage).toHaveBeenCalledWith("https://accounts.google.com/x");
    });
    expect(bodies).toEqual([{ invite_token: TOKEN, return_to: null }]);
    expect(screen.getByText("ou com e-mail e senha")).toBeInTheDocument();
  });

  it("de volta do Google, inclusive ao recarregar, o passo 2 cria a conta sem senha", async () => {
    const sent = api();
    googleIdentity();
    const user = userEvent.setup();
    const { history } = renderApp(`${PATH}?google=ok&step=2`);

    expect(await heading("O que você vai estudar?")).toBeInTheDocument();
    await user.click(await button("Criar conta"));

    await vi.waitFor(() => {
      expect(history.location.pathname).toBe("/welcome");
    });
    expect(sent).toEqual([
      {
        path: "/api/v1/auth/google/signup",
        body: {
          language: "en",
          cefr_level: "A1",
          time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone,
        },
      },
    ]);
  });

  it.each(["?google=ok&step=2", "?google=failed"])(
    "sem identidade do Google (%s), passo 1 com o aviso",
    async (search) => {
      api();
      renderApp(`${PATH}${search}`);

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Não foi possível entrar com o GoogleTente de novo ou use e-mail e senha.",
      );
      expect(await heading("Criar conta")).toBeInTheDocument();
    },
  );

  it("fluxo do Google vencido ao criar volta ao passo 1", async () => {
    api();
    googleIdentity();
    server.use(
      http.post("/api/v1/auth/google/signup", ({ response }) =>
        response.untyped(code(404, "google_flow_expired")),
      ),
    );
    const user = userEvent.setup();
    renderApp(`${PATH}?google=ok&step=2`);

    await user.click(await button("Criar conta"));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível entrar com o Google",
    );
  });

  it("conta do e-mail surgida no meio do caminho vai para a ligação", async () => {
    api();
    googleIdentity("link");
    const { history } = renderApp(`${PATH}?google=ok&step=2`);

    await vi.waitFor(() => {
      expect(history.location.pathname).toBe("/link-google");
    });
  });

  it("e-mail já usado no cadastro pelo Google volta ao passo 1 com ele preenchido", async () => {
    api();
    googleIdentity();
    server.use(
      http.post("/api/v1/auth/google/signup", ({ response }) =>
        response.untyped(code(409, "email_taken")),
      ),
    );
    const user = userEvent.setup();
    const { history } = renderApp(`${PATH}?google=ok&step=2`);

    await user.click(await button("Criar conta"));

    expect(await screen.findByText(/Este e-mail já tem uma conta/)).toBeInTheDocument();
    expect(screen.getByLabelText("E-mail")).toHaveValue("ana@gmail.com");
    expect(history.location.search).toBe("");
  });

  it("convite esgotado na consulta do e-mail", async () => {
    api();
    server.use(
      http.post("/api/v1/signup/email-check", ({ response }) =>
        response.untyped(code(404, "invite_invalid")),
      ),
    );
    const user = userEvent.setup();
    renderApp(PATH);

    await fillAccount(user);

    expect(await heading("Este convite não vale mais")).toBeInTheDocument();
  });

  it("convite esgotado na ida ao Google", async () => {
    api();
    server.use(
      http.get("/api/v1/auth/options", ({ response }) => response(200).json({ google: true })),
      http.post("/api/v1/auth/google/start", ({ response }) =>
        response.untyped(code(404, "invite_invalid")),
      ),
    );
    const user = userEvent.setup();
    renderApp(PATH);

    await user.click(await button("Continuar com o Google"));

    expect(await heading("Este convite não vale mais")).toBeInTheDocument();
  });

  it("convite esgotado no cadastro pelo Google", async () => {
    api();
    googleIdentity();
    server.use(
      http.post("/api/v1/auth/google/signup", ({ response }) =>
        response.untyped(code(404, "invite_invalid")),
      ),
    );
    const user = userEvent.setup();
    renderApp(`${PATH}?google=ok&step=2`);

    await user.click(await button("Criar conta"));

    expect(await heading("Este convite não vale mais")).toBeInTheDocument();
  });

  it.each([
    [429, "Muitas tentativas."],
    [500, "Não foi possível continuar"],
  ])("falha %s na consulta do e-mail mantém o passo 1", async (status, message) => {
    api();
    server.use(
      http.post("/api/v1/signup/email-check", ({ response }) =>
        response.untyped(apiError(status, "erro")),
      ),
    );
    const user = userEvent.setup();
    renderApp(PATH);

    await fillAccount(user);

    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(screen.getByLabelText("E-mail")).toHaveValue("ana@example.com");
  });

  it("limite de tentativas ao criar mantém o passo 2", async () => {
    api();
    server.use(
      http.post("/api/v1/signup", ({ response }) => response.untyped(apiError(429, "erro"))),
    );
    const user = userEvent.setup();
    renderApp(PATH);
    await fillAccount(user);

    await user.click(await button("Criar conta"));

    expect(await screen.findByRole("alert")).toHaveTextContent("Muitas tentativas.");
    expect(await heading("O que você vai estudar?")).toBeInTheDocument();
  });

  it("criar a conta tira do cache o que sobrou de antes", async () => {
    api();
    const user = userEvent.setup();
    const { queryClient } = renderApp(PATH);
    await fillAccount(user);
    queryClient.setQueryData(["sobra"], "de antes");

    await user.click(await button("Criar conta"));

    expect(await heading("Do que você gosta?")).toBeInTheDocument();
    expect(queryClient.getQueryData(["sobra"])).toBeUndefined();
  });

  it.each(["E-mail", "Senha"])(
    "trocar o campo %s depois de voltar exige conferir de novo",
    async (label) => {
      api();
      const user = userEvent.setup();
      const { history } = renderApp(PATH);
      await fillAccount(user);
      await heading("O que você vai estudar?");

      history.back();
      await user.type(await screen.findByLabelText(label), "x");
      history.forward();

      await vi.waitFor(() => {
        expect(history.location.search).toBe("");
      });
      expect(await heading("Criar conta")).toBeInTheDocument();
    },
  );

  it("editar durante a consulta do e-mail descarta o resultado dela", async () => {
    api();
    let answer = (): void => undefined;
    const held = new Promise<void>((resolve) => {
      answer = resolve;
    });
    let answered = false;
    server.use(
      http.post("/api/v1/signup/email-check", async ({ response }) => {
        await held;
        answered = true;
        return response(204).empty();
      }),
    );
    const user = userEvent.setup();
    const { history } = renderApp(PATH);
    await fillAccount(user);

    await user.type(screen.getByLabelText("E-mail"), "x");
    answer();
    await vi.waitFor(() => {
      expect(answered).toBe(true);
    });
    await new Promise((resolve) => setTimeout(resolve, 50));

    expect(history.location.search).toBe("");
    expect(await heading("Criar conta")).toBeInTheDocument();
  });

  it.each([
    ["invalid_email", "Confira o e-mail."],
    ["password_too_short", "Use 8 caracteres ou mais."],
  ])("ao criar, %s volta ao passo 1 com o erro no campo", async (value, message) => {
    api();
    server.use(http.post("/api/v1/signup", ({ response }) => response.untyped(code(422, value))));
    const user = userEvent.setup();
    renderApp(PATH);
    await fillAccount(user);

    await user.click(await button("Criar conta"));

    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(await heading("Criar conta")).toBeInTheDocument();
  });
});
