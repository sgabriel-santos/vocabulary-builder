import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { renderApp } from "@/test/app";
import { apiError, http } from "@/test/handlers";
import { server } from "@/test/server";

function pendingLink() {
  server.use(
    http.get("/api/v1/auth/google/pending", ({ response }) =>
      response(200).json({ step: "link", email: "ana@gmail.com" }),
    ),
  );
}

async function submitPassword(password = "dev-password-123") {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("Senha"), password);
  await user.click(screen.getByRole("button", { name: "Entrar" }));
}

describe("rota /link-google", () => {
  it("mostra o e-mail do Google, envia a senha e entra", async () => {
    pendingLink();
    let sentBody: unknown;
    server.use(
      http.post("/api/v1/auth/google/link", async ({ request, response }) => {
        sentBody = await request.json();
        server.use(
          http.get("/api/v1/auth/me", ({ response: me }) =>
            me(200).json({ id: "u1", email: "ana@gmail.com" }),
          ),
        );
        return response(204).empty();
      }),
    );
    const { history } = renderApp("/link-google");

    expect(await screen.findByText("ana@gmail.com")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Você já tem uma conta" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Voltar" })).toHaveAttribute("href", "/login");
    await submitPassword();

    await vi.waitFor(() => {
      expect(history.location.pathname).toBe("/");
    });
    expect(sentBody).toEqual({ password: "dev-password-123" });
  });

  it("marca o campo quando a senha está errada", async () => {
    pendingLink();
    server.use(
      http.post("/api/v1/auth/google/link", ({ response }) =>
        response.untyped(apiError(401, "Invalid password")),
      ),
    );
    const { history } = renderApp("/link-google");

    await submitPassword("errada-123");

    expect(await screen.findByRole("alert")).toHaveTextContent("Senha incorreta. Tente de novo.");
    expect(screen.getByLabelText("Senha")).toHaveAttribute("aria-invalid", "true");
    expect(history.location.pathname).toBe("/link-google");
  });

  it("leva a conta suspensa ao login, com o aviso", async () => {
    pendingLink();
    server.use(
      http.post("/api/v1/auth/google/link", ({ response }) =>
        response(403).json({ detail: { code: "account_suspended" } }),
      ),
    );
    const { history } = renderApp("/link-google");

    await submitPassword();

    expect(await screen.findByRole("alert")).toHaveTextContent("Sua conta está suspensa");
    expect(history.location.pathname).toBe("/login");
  });

  it.each(["ao abrir", "ao enviar a senha"])(
    "com o fluxo vencido %s, vai ao login com o aviso de falha",
    async (moment) => {
      if (moment === "ao enviar a senha") {
        pendingLink();
        server.use(
          http.post("/api/v1/auth/google/link", ({ response }) =>
            response(404).json({ detail: { code: "google_flow_expired" } }),
          ),
        );
      }
      const { history } = renderApp("/link-google");
      if (moment === "ao enviar a senha") await submitPassword();

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Não foi possível entrar com o Google",
      );
      expect(history.location.pathname).toBe("/login");
    },
  );

  it("com identidade de cadastro, vai ao login com o aviso de falha", async () => {
    server.use(
      http.get("/api/v1/auth/google/pending", ({ response }) =>
        response(200).json({ step: "signup", email: "ana@gmail.com" }),
      ),
    );
    const { history } = renderApp("/link-google");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível entrar com o Google",
    );
    expect(history.location.pathname).toBe("/login");
  });

  it.each([
    ["falha de rede", () => Response.error()],
    ["erro do servidor", () => new Response(null, { status: 503 })],
  ])("com %s ao abrir, permite tentar de novo", async (_name, failure) => {
    server.use(
      http.get("/api/v1/auth/google/pending", ({ response }) => response.untyped(failure())),
    );
    const user = userEvent.setup();
    const { history } = renderApp("/link-google");

    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar");
    expect(history.location.pathname).toBe("/link-google");

    pendingLink();
    await user.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByText("ana@gmail.com")).toBeInTheDocument();
  });

  it("avisa do limite de tentativas ao enviar a senha", async () => {
    pendingLink();
    server.use(
      http.post("/api/v1/auth/google/link", ({ response }) =>
        response.untyped(apiError(429, "Too many attempts")),
      ),
    );
    renderApp("/link-google");

    await submitPassword();

    expect(await screen.findByRole("alert")).toHaveTextContent("Muitas tentativas.");
    expect(screen.getByLabelText("Senha")).not.toHaveAttribute("aria-invalid", "true");
  });
});
