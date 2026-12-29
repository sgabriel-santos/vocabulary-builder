import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { apiError, http } from "@/test/handlers";
import { renderWithQuery } from "@/test/render";
import { server } from "@/test/server";

import { LoginForm } from "./LoginForm";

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

  it("não oferece recuperação de senha nem cadastro com o Google", () => {
    renderWithQuery(<LoginForm onLoggedIn={vi.fn()} />);

    expect(screen.queryByText(/esqueci minha senha/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/google/i)).not.toBeInTheDocument();
  });
});
