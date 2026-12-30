import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { onTestFinished } from "vitest";

import { leavePage } from "@/lib/leave-page";

import { apiError, http } from "@/test/handlers";
import { renderWithQuery } from "@/test/render";
import { server } from "@/test/server";

import { LoginForm } from "./LoginForm";

vi.mock("@/lib/leave-page", () => ({ leavePage: vi.fn() }));

async function submitLogin(email = "dev@example.com", password = "dev-password-123") {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("E-mail"), email);
  await user.type(screen.getByLabelText("Senha"), password);
  await user.click(screen.getByRole("button", { name: "Entrar" }));
}

describe("LoginForm", () => {
  it("envia as credenciais e chama onLoggedIn no sucesso", async () => {
    let sentBody: unknown;
    server.use(
      http.post("/api/v1/auth/login", async ({ request, response }) => {
        sentBody = await request.json();
        return response(204).empty();
      }),
    );
    const onLoggedIn = vi.fn();
    renderWithQuery(<LoginForm onLoggedIn={onLoggedIn} />);

    await submitLogin();

    await vi.waitFor(() => {
      expect(onLoggedIn).toHaveBeenCalledOnce();
    });
    expect(sentBody).toEqual({ email: "dev@example.com", password: "dev-password-123" });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("mostra mensagem genérica quando as credenciais são inválidas (401)", async () => {
    server.use(
      http.post("/api/v1/auth/login", ({ response }) =>
        response.untyped(apiError(401, "Invalid email or password")),
      ),
    );
    const onLoggedIn = vi.fn();
    renderWithQuery(<LoginForm onLoggedIn={onLoggedIn} />);

    await submitLogin("dev@example.com", "senha-errada");

    expect(await screen.findByRole("alert")).toHaveTextContent("E-mail ou senha inválidos");
    expect(screen.getByLabelText("E-mail")).toHaveValue("dev@example.com");
    expect(screen.getByLabelText("Senha")).toHaveAttribute("aria-invalid", "true");
    expect(onLoggedIn).not.toHaveBeenCalled();
  });

  it("avisa que a conta está suspensa (403), sem marcar a senha como errada", async () => {
    server.use(
      http.post("/api/v1/auth/login", ({ response }) =>
        response(403).json({ detail: { code: "account_suspended" } }),
      ),
    );
    const onLoggedIn = vi.fn();
    renderWithQuery(<LoginForm onLoggedIn={onLoggedIn} />);

    await submitLogin();

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Sua conta está suspensa");
    expect(alert).toHaveTextContent("Fale com quem convidou você.");
    expect(screen.getByLabelText("Senha")).toHaveAttribute("aria-invalid", "false");
    expect(onLoggedIn).not.toHaveBeenCalled();
  });

  it("mostra a mensagem de limite de tentativas (429)", async () => {
    server.use(
      http.post("/api/v1/auth/login", ({ response }) =>
        response.untyped(apiError(429, "Too many login attempts")),
      ),
    );
    renderWithQuery(<LoginForm onLoggedIn={vi.fn()} />);

    await submitLogin();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Muitas tentativas. Aguarde um minuto e tente de novo.",
    );
  });

  it("mostra e esconde a senha sem perder o foco nem enviar", async () => {
    let requests = 0;
    server.use(
      http.post("/api/v1/auth/login", ({ response }) => {
        requests += 1;
        return response(204).empty();
      }),
    );
    const user = userEvent.setup();
    const onLoggedIn = vi.fn();
    renderWithQuery(<LoginForm onLoggedIn={onLoggedIn} />);
    // Com os dois campos preenchidos, nada além do tipo do botão impediria o envio.
    await user.type(screen.getByLabelText("E-mail"), "dev@example.com");
    const password = screen.getByLabelText("Senha");
    await user.type(password, "segredo");

    await user.click(screen.getByRole("button", { name: "Mostrar senha", pressed: false }));

    expect(password).toHaveAttribute("type", "text");
    expect(password).toHaveFocus();

    await user.click(screen.getByRole("button", { name: "Esconder senha", pressed: true }));

    expect(password).toHaveAttribute("type", "password");
    expect(onLoggedIn).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Entrar" }));
    await vi.waitFor(() => {
      expect(onLoggedIn).toHaveBeenCalledOnce();
    });
    expect(requests).toBe(1);
  });

  it("não oferece recuperação de senha", () => {
    renderWithQuery(<LoginForm onLoggedIn={vi.fn()} />);

    expect(screen.queryByText(/esqueci minha senha/i)).not.toBeInTheDocument();
    expect(screen.getByText("O Nexo está em beta, só para convidados.")).toBeInTheDocument();
  });
});

const ANDROID = "Mozilla/5.0 (Linux; Android 15) Chrome/159.0";
const DESKTOP = "Mozilla/5.0 (X11; Linux x86_64) Chrome/159.0";
const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1";
const GOOGLE_BUTTON = { name: "Continuar com o Google" };

function mockDevice(userAgent: string, installed: boolean) {
  const agent = vi.spyOn(navigator, "userAgent", "get").mockReturnValue(userAgent);
  const media = vi.spyOn(window, "matchMedia").mockImplementation(
    (query) =>
      ({
        matches: installed && query === "(display-mode: standalone)",
        media: query,
        addEventListener: () => undefined,
        removeEventListener: () => undefined,
      }) as unknown as MediaQueryList,
  );
  onTestFinished(() => {
    agent.mockRestore();
    media.mockRestore();
  });
}

function googleOptions(google: boolean) {
  let answered = 0;
  server.use(
    http.get("/api/v1/auth/options", ({ response }) => {
      answered += 1;
      return response(200).json({ google });
    }),
  );
  return () => answered;
}

describe("LoginForm com o Google", () => {
  beforeEach(() => {
    vi.mocked(leavePage).mockClear();
  });

  it.each([
    ["no navegador do Android", ANDROID, false],
    ["no navegador do iPhone", IPHONE, false],
    ["no app instalado no Android", ANDROID, true],
    ["no app instalado no computador", DESKTOP, true],
  ])("mostra o botão %s", async (_, userAgent, installed) => {
    mockDevice(userAgent, installed);
    googleOptions(true);
    renderWithQuery(<LoginForm onLoggedIn={vi.fn()} />);

    expect(await screen.findByRole("button", GOOGLE_BUTTON)).toBeInTheDocument();
    expect(screen.getByText("ou")).toBeInTheDocument();
  });

  it.each([
    ["no app instalado no iPhone", IPHONE, true, true],
    ["sem as credenciais no servidor", ANDROID, false, false],
  ])("não mostra o botão nem a divisória %s", async (_, userAgent, installed, google) => {
    mockDevice(userAgent, installed);
    const answered = googleOptions(google);
    renderWithQuery(<LoginForm onLoggedIn={vi.fn()} />);

    await vi.waitFor(() => {
      expect(answered()).toBe(1);
    });
    expect(screen.queryByRole("button", GOOGLE_BUTTON)).not.toBeInTheDocument();
    expect(screen.queryByText("ou")).not.toBeInTheDocument();
  });

  it.each([
    ["failed", "alert", "Não foi possível entrar com o Google", "Tente de novo ou use sua senha."],
    ["suspended", "alert", "Sua conta está suspensa", "Fale com quem convidou você."],
    [
      "no_invite",
      "status",
      "Peça um convite para criar sua conta",
      "O Nexo está em beta, só para convidados.",
    ],
  ] as const)("mostra o aviso de retorno %s", (googleReturn, role, title, description) => {
    renderWithQuery(<LoginForm onLoggedIn={vi.fn()} googleReturn={googleReturn} />);

    expect(screen.getByRole(role)).toHaveTextContent(title);
    expect(screen.getByRole(role)).toHaveTextContent(description);
    // No aviso sem convite, a frase do rodapé repetiria o texto.
    expect(screen.getAllByText("O Nexo está em beta, só para convidados.")).toHaveLength(1);
  });

  it("vai ao Google levando o destino e reativa o botão ao voltar pelo histórico", async () => {
    mockDevice(ANDROID, false);
    googleOptions(true);
    let sentBody: unknown;
    server.use(
      http.post("/api/v1/auth/google/start", async ({ request, response }) => {
        sentBody = await request.json();
        return response(200).json({ authorization_url: "https://accounts.google.com/auth" });
      }),
    );
    const user = userEvent.setup();
    renderWithQuery(<LoginForm onLoggedIn={vi.fn()} redirect="/terms" />);

    await user.click(await screen.findByRole("button", GOOGLE_BUTTON));

    await vi.waitFor(() => {
      expect(leavePage).toHaveBeenCalledWith("https://accounts.google.com/auth");
    });
    expect(sentBody).toEqual({ invite_token: null, return_to: "/terms" });
    expect(screen.getByRole("button", GOOGLE_BUTTON)).toBeDisabled();

    act(() => {
      window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
    });

    await vi.waitFor(() => {
      expect(screen.getByRole("button", GOOGLE_BUTTON)).toBeEnabled();
    });
  });

  it("avisa quando a ida ao Google falha", async () => {
    mockDevice(ANDROID, false);
    googleOptions(true);
    server.use(
      http.post("/api/v1/auth/google/start", ({ response }) =>
        response(503).json({ detail: { code: "google_unavailable" } }),
      ),
    );
    const user = userEvent.setup();
    renderWithQuery(<LoginForm onLoggedIn={vi.fn()} />);

    await user.click(await screen.findByRole("button", GOOGLE_BUTTON));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível entrar com o Google",
    );
    expect(leavePage).not.toHaveBeenCalled();
    expect(screen.getByRole("button", GOOGLE_BUTTON)).toBeEnabled();
  });

  it("avisa do limite de tentativas na ida ao Google", async () => {
    mockDevice(ANDROID, false);
    googleOptions(true);
    server.use(
      http.post("/api/v1/auth/google/start", ({ response }) =>
        response.untyped(apiError(429, "Too many attempts")),
      ),
    );
    const user = userEvent.setup();
    renderWithQuery(<LoginForm onLoggedIn={vi.fn()} />);

    await user.click(await screen.findByRole("button", GOOGLE_BUTTON));

    expect(await screen.findByRole("alert")).toHaveTextContent("Muitas tentativas.");
  });
});
