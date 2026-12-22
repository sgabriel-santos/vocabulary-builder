import { fireEvent, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { mockDesktop } from "@/test/viewport";

import { CaptureForm } from "./CaptureForm";

const TERM_ID = "01900000-0000-7000-8000-000000000001";

function captureResponse(created: boolean, language: "en" | "ko" = "en") {
  return {
    created,
    term: { id: TERM_ID, text: "give up" },
    occurrence_id: "01900000-0000-7000-8000-000000000002",
    language,
  };
}

function captureError(detail: { code: string; field?: string; max?: number }) {
  return HttpResponse.json({ detail }, { status: 422 });
}

describe("CaptureForm", () => {
  it("preenche o termo recebido da busca, sem salvar", async () => {
    await renderWithRouter(<CaptureForm initialTerm="serendipity" />);

    expect(screen.getByLabelText("Termo")).toHaveValue("serendipity");
  });

  it("não envia nem deixa o Enter padrão agir durante a composição IME", async () => {
    let posts = 0;
    server.use(
      http.post("/api/v1/terms", ({ response }) => {
        posts += 1;
        return response(201).json(captureResponse(true));
      }),
    );
    await renderWithRouter(<CaptureForm />);
    const user = userEvent.setup();
    const termInput = screen.getByLabelText("Termo");
    await user.type(termInput, "사과");

    expect(fireEvent.keyDown(termInput, { key: "Enter", isComposing: true })).toBe(false);
    expect(fireEvent.keyDown(termInput, { key: "Enter", keyCode: 229 })).toBe(false);
    expect(fireEvent.keyDown(termInput, { key: "Enter" })).toBe(true);
    expect(posts).toBe(0);
  });

  it("envia campos opcionais vazios como null", async () => {
    let sentBody: unknown;
    server.use(
      http.post("/api/v1/terms", async ({ request, response }) => {
        sentBody = await request.json();
        return response(201).json(captureResponse(true));
      }),
    );
    await renderWithRouter(<CaptureForm />);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("Termo"), "give up");
    await user.type(screen.getByLabelText(/Frase em que apareceu/), "   ");
    await user.click(screen.getByRole("button", { name: "Salvar termo" }));

    await screen.findByText("Termo salvo.");
    expect(sentBody).toEqual({
      term: "give up",
      context_sentence: null,
      source_url: null,
      source_timestamp: null,
      notes: null,
    });
  });

  it("limpa o formulário, refoca o termo e avisa ao salvar um termo novo", async () => {
    let sentBody: unknown;
    server.use(
      http.post("/api/v1/terms", async ({ request, response }) => {
        sentBody = await request.json();
        return response(201).json(captureResponse(true));
      }),
    );
    await renderWithRouter(<CaptureForm />);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("Termo"), "give up");
    await user.type(screen.getByLabelText(/Frase em que apareceu/), "Never give up.");
    await user.click(screen.getByRole("button", { name: /Mais detalhes/ }));
    await user.type(screen.getByLabelText("Link da fonte"), "https://example.com");
    await user.type(screen.getByLabelText("Minuto"), "1:02");
    await user.type(screen.getByLabelText("Notas"), "desistir");
    await user.click(screen.getByRole("button", { name: "Salvar termo" }));

    expect(await screen.findByText("Termo salvo.")).toBeInTheDocument();
    expect(sentBody).toEqual({
      term: "give up",
      context_sentence: "Never give up.",
      source_url: "https://example.com",
      source_timestamp: "1:02",
      notes: "desistir",
    });
    for (const label of ["Termo", /Frase em que apareceu/, "Link da fonte", "Minuto", "Notas"]) {
      expect(screen.getByLabelText(label)).toHaveValue("");
    }
    expect(screen.getByLabelText("Termo")).toHaveFocus();
  });

  it("avisa que o termo já existia e leva ao detalhe pela ação do toast", async () => {
    server.use(
      http.post("/api/v1/terms", ({ response }) => response(201).json(captureResponse(false))),
    );
    const { router } = await renderWithRouter(<CaptureForm />, { path: "/capture" });
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("Termo"), "Give Up!");
    await user.click(screen.getByRole("button", { name: "Salvar termo" }));

    expect(
      await screen.findByText("Termo já existia; nova ocorrência adicionada."),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Ver termo" }));
    await vi.waitFor(() => {
      expect(router.state.location.pathname).toBe(`/terms/${TERM_ID}`);
    });
  });

  it.each([
    [
      { code: "invalid_timestamp", field: "source_timestamp" },
      "Minuto",
      "Use o formato ss, mm:ss ou h:mm:ss.",
    ],
    [
      { code: "invalid_url", field: "source_url" },
      "Link da fonte",
      "Informe uma URL começando com http:// ou https://.",
    ],
    [
      { code: "notes_overflow", field: "notes", max: 2000 },
      "Notas",
      "As notas do termo ultrapassariam 2000 caracteres. Edite as notas existentes.",
    ],
    [
      { code: "term_no_alnum", field: "term" },
      "Termo",
      "O termo precisa ter ao menos uma letra ou número.",
    ],
  ])("mostra o erro %o no campo %s e mantém o que foi digitado", async (detail, label, message) => {
    server.use(
      http.post("/api/v1/terms", ({ response }) => response.untyped(captureError(detail))),
    );
    await renderWithRouter(<CaptureForm />);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("Termo"), "give up");
    await user.click(screen.getByRole("button", { name: "Salvar termo" }));

    // Erro num campo recolhido abre o bloco "Mais detalhes".
    const error = await screen.findByText(message);
    const input = screen.getByLabelText(label);
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAccessibleDescription(message);
    expect(error).not.toHaveAttribute("role", "alert");
    expect(screen.getByLabelText("Termo")).toHaveValue("give up");
  });

  it("mostra mensagem geral quando a falha não é de um campo", async () => {
    server.use(
      http.post("/api/v1/terms", ({ response }) =>
        response.untyped(HttpResponse.json({ detail: "boom" }, { status: 500 })),
      ),
    );
    await renderWithRouter(<CaptureForm />);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("Termo"), "give up");
    await user.click(screen.getByRole("button", { name: "Salvar termo" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível concluir a operação. Tente novamente.",
    );
  });

  it("desabilita o botão durante o envio", async () => {
    let release: () => void = () => undefined;
    const pending = new Promise<void>((resolve) => {
      release = resolve;
    });
    server.use(
      http.post("/api/v1/terms", async ({ response }) => {
        await pending;
        return response(201).json(captureResponse(true));
      }),
    );
    await renderWithRouter(<CaptureForm />);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("Termo"), "give up");
    await user.click(screen.getByRole("button", { name: "Salvar termo" }));

    expect(await screen.findByRole("button", { name: "Salvando…" })).toBeDisabled();
    release();
    expect(await screen.findByRole("button", { name: "Salvar termo" })).toBeEnabled();
  });

  it("avisa onde salvou quando o idioma da resposta difere do exibido", async () => {
    server.use(
      http.post("/api/v1/terms", ({ response }) => response(201).json(captureResponse(true, "ko"))),
    );
    await renderWithRouter(<CaptureForm />);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("Termo"), "사과");
    await user.click(screen.getByRole("button", { name: "Salvar termo" }));

    expect(await screen.findByText("Salvo em Coreano.")).toBeInTheDocument();
  });

  it("não avisa quando o idioma é o exibido", async () => {
    server.use(
      http.post("/api/v1/terms", ({ response }) => response(201).json(captureResponse(true))),
    );
    await renderWithRouter(<CaptureForm />);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("Termo"), "give up");
    await user.click(screen.getByRole("button", { name: "Salvar termo" }));

    expect(await screen.findByText("Termo salvo.")).toBeInTheDocument();
    expect(screen.queryByText(/Salvo em/)).not.toBeInTheDocument();
  });

  it("recolhe os detalhes no celular e os mostra abertos no desktop", async () => {
    await renderWithRouter(<CaptureForm />);
    expect(screen.queryByLabelText("Notas")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Mais detalhes/ })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
  });

  it("no desktop, não tem botão para recolher os detalhes", async () => {
    mockDesktop();
    await renderWithRouter(<CaptureForm />);

    expect(screen.getByLabelText("Notas")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Mais detalhes/ })).not.toBeInTheDocument();
  });
});
