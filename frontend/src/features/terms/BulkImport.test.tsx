import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import type { components } from "@/api/schema";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { mockDesktop } from "@/test/viewport";

import { BulkImport } from "./BulkImport";

type Preview = components["schemas"]["BulkPreviewResponse"];
type BulkLine = components["schemas"]["BulkLineResponse"];

const TEXT = "give up | Never give up.\nlook into\n\n| sem termo\nGive up!";

const INVALID_LINE: BulkLine = {
  line_number: 4,
  term: "",
  context_sentence: "sem termo",
  status: "invalid",
  duplicate_in_batch: false,
  error: { code: "term_required", field: "term" },
};

const PREVIEW: Preview = {
  lines: [
    {
      line_number: 1,
      term: "give up",
      context_sentence: "Never give up.",
      status: "new",
      duplicate_in_batch: false,
      error: null,
    },
    {
      line_number: 2,
      term: "look into",
      context_sentence: null,
      status: "existing",
      duplicate_in_batch: false,
      error: null,
    },
    INVALID_LINE,
    {
      line_number: 5,
      term: "Give up!",
      context_sentence: null,
      status: "existing",
      duplicate_in_batch: true,
      error: null,
    },
  ],
  totals: { new: 1, existing: 2, invalid: 1 },
  source_url: null,
  language: "en",
};

const ONLY_INVALID: Preview = {
  lines: [INVALID_LINE],
  totals: { new: 0, existing: 0, invalid: 1 },
  source_url: null,
  language: "en",
};

function servePreview(preview: Preview) {
  const bodies: unknown[] = [];
  server.use(
    http.post("/api/v1/terms/bulk/preview", async ({ request, response }) => {
      bodies.push(await request.json());
      return response(200).json(preview);
    }),
  );
  return bodies;
}

function typeList(value: string) {
  fireEvent.change(screen.getByLabelText("Termos, um por linha"), { target: { value } });
}

async function pasteAndPreview(text = TEXT) {
  const user = userEvent.setup();
  const textarea = screen.getByLabelText("Termos, um por linha");
  await user.click(textarea);
  await user.paste(text);
  await user.click(screen.getByRole("button", { name: /^Pré-visualizar/ }));
  return user;
}

describe("BulkImport", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it("mostra a prévia com status, motivo, repetidos e totais", async () => {
    const bodies = servePreview(PREVIEW);
    await renderWithRouter(<BulkImport />);
    await pasteAndPreview();

    const previewSection = await screen.findByRole("region", { name: "Prévia da importação" });
    expect(bodies).toEqual([{ text: TEXT, source_url: null }]);
    expect(previewSection).toHaveTextContent("1 novo2 já existem1 inválida");
    const rows = within(previewSection).getAllByRole("listitem");
    expect(rows).toHaveLength(4);
    expect(rows[0]).toHaveTextContent("give upNever give up.Novo");
    expect(rows[1]).toHaveTextContent("Já existe");
    expect(rows[2]).toHaveTextContent("Inválida");
    expect(rows[2]).toHaveTextContent("Informe o termo.");
    expect(rows[3]).toHaveTextContent("repetido no lote");
    expect(screen.getByRole("button", { name: "Importar 1 termo" })).toBeEnabled();
  });

  it.each([
    ["en", "give up"],
    ["ko", "맛있다"],
  ] as const)("com o campo vazio, mostra exemplos no idioma ativo (%s)", async (active, term) => {
    server.use(
      http.get("/api/v1/languages", ({ response }) =>
        response(200).json({
          active,
          studying: [{ language: active, name: "Idioma", due_count: 0 }],
          available: [],
        }),
      ),
    );
    await renderWithRouter(<BulkImport />);

    const field = screen.getByLabelText("Termos, um por linha");
    await waitFor(() => {
      expect(field).toHaveAttribute("placeholder", expect.stringContaining(`\n${term}\n`));
    });
    expect(field).toHaveValue("");
  });

  it("editar o texto descarta a prévia", async () => {
    servePreview(PREVIEW);
    await renderWithRouter(<BulkImport />);
    const user = await pasteAndPreview();
    await screen.findByRole("region", { name: "Prévia da importação" });

    await user.type(screen.getByLabelText("Termos, um por linha"), "x");

    expect(screen.queryByRole("region", { name: "Prévia da importação" })).not.toBeInTheDocument();
  });

  it("desabilita 'Importar' quando não há linha válida", async () => {
    servePreview(ONLY_INVALID);
    await renderWithRouter(<BulkImport />);
    await pasteAndPreview("| sem termo");

    const previewSection = await screen.findByRole("region", { name: "Prévia da importação" });
    expect(previewSection).toHaveTextContent("Nenhuma linha válida para importar.");
    expect(screen.getByRole("button", { name: "Importar" })).toBeDisabled();
  });

  it("confirma com o mesmo texto e mostra o resumo", async () => {
    servePreview(PREVIEW);
    let confirmBody: unknown;
    server.use(
      http.post("/api/v1/terms/bulk", async ({ request, response }) => {
        confirmBody = await request.json();
        return response(200).json({
          terms_created: 1,
          occurrences_added: 2,
          lines_ignored: 1,
          language: "en",
        });
      }),
    );
    await renderWithRouter(<BulkImport />);
    const user = await pasteAndPreview();

    await user.click(await screen.findByRole("button", { name: "Importar 1 termo" }));

    expect(await screen.findByRole("status")).toHaveTextContent(
      "1 termos criados, 2 ocorrências adicionadas a termos existentes, 1 linhas ignoradas.",
    );
    expect(confirmBody).toEqual({ text: TEXT, source_url: null });
    expect(screen.getByRole("link", { name: "Ver lista" })).toHaveAttribute("href", "/terms");

    await user.click(screen.getByRole("button", { name: "Importar outra lista" }));
    expect(screen.getByLabelText("Termos, um por linha")).toHaveValue("");
  });

  it("envia o link de origem na prévia e na confirmação e o mostra na prévia", async () => {
    const bodies = servePreview({ ...PREVIEW, source_url: "https://youtu.be/abc" });
    let confirmBody: unknown;
    server.use(
      http.post("/api/v1/terms/bulk", async ({ request, response }) => {
        confirmBody = await request.json();
        return response(200).json({
          terms_created: 1,
          occurrences_added: 2,
          lines_ignored: 1,
          language: "en",
        });
      }),
    );
    await renderWithRouter(<BulkImport />);
    const user = userEvent.setup();
    await user.type(
      screen.getByLabelText("Link de origem (opcional, vale para todos)"),
      " https://youtu.be/abc?t=42 ",
    );
    await pasteAndPreview();

    const previewSection = await screen.findByRole("region", { name: "Prévia da importação" });
    expect(bodies).toEqual([{ text: TEXT, source_url: "https://youtu.be/abc?t=42" }]);
    expect(
      within(previewSection).getByRole("link", { name: "https://youtu.be/abc" }),
    ).toHaveAttribute("href", "https://youtu.be/abc");

    await user.click(screen.getByRole("button", { name: "Importar 1 termo" }));
    await screen.findByRole("status");
    expect(confirmBody).toEqual({ text: TEXT, source_url: "https://youtu.be/abc?t=42" });

    await user.click(screen.getByRole("button", { name: "Importar outra lista" }));
    expect(screen.getByLabelText("Link de origem (opcional, vale para todos)")).toHaveValue("");
  });

  it("editar o link descarta a prévia", async () => {
    servePreview(PREVIEW);
    await renderWithRouter(<BulkImport />);
    const user = await pasteAndPreview();
    await screen.findByRole("region", { name: "Prévia da importação" });

    await user.type(screen.getByLabelText("Link de origem (opcional, vale para todos)"), "h");

    expect(screen.queryByRole("region", { name: "Prévia da importação" })).not.toBeInTheDocument();
  });

  it("mostra o erro de link inválido", async () => {
    server.use(
      http.post("/api/v1/terms/bulk/preview", ({ response }) =>
        response(422).json({ detail: { code: "invalid_url", field: "source_url" } }),
      ),
    );
    await renderWithRouter(<BulkImport />);
    await pasteAndPreview();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Informe uma URL começando com http:// ou https://.",
    );
  });

  it.each([
    [1000, "Pré-visualizar 1.000 termos", false],
    [1001, "Pré-visualizar", true],
  ])("com %i linhas, o botão é '%s'", async (count, name, blocked) => {
    const bodies = servePreview(PREVIEW);
    await renderWithRouter(<BulkImport />);
    typeList(`${"a\n".repeat(count)}\n  \n`);

    const button = screen.getByRole("button", { name });
    expect(button).toHaveProperty("disabled", blocked);
    if (blocked) {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "São 1.001 linhas e o limite é 1.000. Divida a lista em partes.",
      );
    } else {
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    }
    expect(bodies).toEqual([]);
  });

  it("falha na prévia mantém o texto e deixa tentar de novo", async () => {
    let fail = true;
    server.use(
      http.post("/api/v1/terms/bulk/preview", ({ response }) => {
        if (fail) return response.untyped(HttpResponse.json({ detail: "boom" }, { status: 500 }));
        return response(200).json(PREVIEW);
      }),
    );
    await renderWithRouter(<BulkImport />);
    const user = await pasteAndPreview();

    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível gerar a prévia.");
    expect(screen.getByLabelText("Termos, um por linha")).toHaveValue(TEXT);
    expect(screen.queryByRole("button", { name: /^Importar/ })).not.toBeInTheDocument();

    fail = false;
    await user.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByRole("button", { name: "Importar 1 termo" })).toBeEnabled();
  });

  it("no celular, a prévia só é pedida pelo botão", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const bodies = servePreview(PREVIEW);
    await renderWithRouter(<BulkImport />);
    typeList("give up");

    await act(() => vi.advanceTimersByTimeAsync(2000));

    expect(bodies).toEqual([]);
    expect(screen.getByRole("button", { name: "Pré-visualizar 1 termo" })).toBeEnabled();
  });

  it("mostra que nada foi salvo quando a confirmação falha", async () => {
    servePreview(PREVIEW);
    server.use(
      http.post("/api/v1/terms/bulk", ({ response }) =>
        response.untyped(HttpResponse.json({ detail: "boom" }, { status: 500 })),
      ),
    );
    await renderWithRouter(<BulkImport />);
    const user = await pasteAndPreview();

    await user.click(await screen.findByRole("button", { name: "Importar 1 termo" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível importar. Nenhum termo foi salvo; tente novamente.",
    );
    expect(screen.getByRole("region", { name: "Prévia da importação" })).toBeInTheDocument();
  });
});

describe("BulkImport no desktop", () => {
  beforeEach(() => {
    mockDesktop();
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("pede uma só prévia, 500 ms depois da última alteração", async () => {
    const bodies = servePreview(PREVIEW);
    await renderWithRouter(<BulkImport />);

    typeList("give");
    await act(() => vi.advanceTimersByTimeAsync(300));
    typeList("give up");
    await act(() => vi.advanceTimersByTimeAsync(300));
    expect(bodies).toEqual([]);
    expect(screen.getByRole("button", { name: "Importar" })).toBeDisabled();

    await act(() => vi.advanceTimersByTimeAsync(300));

    expect(await screen.findByRole("button", { name: "Importar 1 termo" })).toBeEnabled();
    expect(bodies).toEqual([{ text: "give up", source_url: null }]);
  });

  it("ignora a resposta antiga e bloqueia a importação até a prévia corresponder", async () => {
    let release: () => void = () => undefined;
    const pending = new Promise<void>((resolve) => {
      release = resolve;
    });
    server.use(
      http.post("/api/v1/terms/bulk/preview", async ({ request, response }) => {
        const body = await request.json();
        if (body.text !== "antigo") return response(200).json(ONLY_INVALID);
        await pending;
        return response(200).json(PREVIEW);
      }),
    );
    await renderWithRouter(<BulkImport />);

    typeList("antigo");
    await act(() => vi.advanceTimersByTimeAsync(600));
    typeList("| novo");
    expect(screen.getByRole("button", { name: "Importar" })).toBeDisabled();
    await act(() => vi.advanceTimersByTimeAsync(600));
    release();
    await act(() => vi.advanceTimersByTimeAsync(100));

    expect(await screen.findByText("Nenhuma linha válida para importar.")).toBeInTheDocument();
    expect(screen.queryByText("look into")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Importar" })).toBeDisabled();
  });

  it("descarta a prévia quando o refetch falha e libera de novo após tentar", async () => {
    let fail = false;
    server.use(
      http.post("/api/v1/terms/bulk/preview", ({ response }) => {
        if (fail) return response.untyped(HttpResponse.json({ detail: "boom" }, { status: 500 }));
        return response(200).json(PREVIEW);
      }),
    );
    const { queryClient } = await renderWithRouter(<BulkImport />);
    typeList("give up");
    await act(() => vi.advanceTimersByTimeAsync(600));
    expect(await screen.findByRole("button", { name: "Importar 1 termo" })).toBeEnabled();

    // A troca do idioma ativo invalida todas as queries.
    fail = true;
    await act(() => queryClient.invalidateQueries());

    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível gerar a prévia.");
    expect(screen.getByRole("button", { name: "Importar" })).toBeDisabled();
    expect(screen.queryByText("look into")).not.toBeInTheDocument();

    fail = false;
    fireEvent.click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByRole("button", { name: "Importar 1 termo" })).toBeEnabled();
  });

  it("não pede a prévia com mais de 1.000 linhas", async () => {
    const bodies = servePreview(PREVIEW);
    await renderWithRouter(<BulkImport />);
    typeList("a\n".repeat(1001));

    await act(() => vi.advanceTimersByTimeAsync(1000));

    expect(bodies).toEqual([]);
    expect(screen.getByRole("button", { name: "Importar" })).toBeDisabled();
    expect(
      screen.getByText("A prévia aparece aqui quando a lista tiver até 1.000 linhas."),
    ).toBeInTheDocument();
  });

  it("falha na prévia automática avisa no painel e mantém o texto", async () => {
    server.use(
      http.post("/api/v1/terms/bulk/preview", ({ response }) =>
        response.untyped(HttpResponse.json({ detail: "boom" }, { status: 500 })),
      ),
    );
    await renderWithRouter(<BulkImport />);
    typeList("give up");

    await act(() => vi.advanceTimersByTimeAsync(1000));

    const panel = screen.getByRole("region", { name: "Prévia da importação" });
    expect(await within(panel).findByRole("alert")).toHaveTextContent(
      "Não foi possível gerar a prévia.",
    );
    expect(within(panel).getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
    expect(within(panel).getByRole("button", { name: "Importar" })).toBeDisabled();
    expect(screen.getByLabelText("Termos, um por linha")).toHaveValue("give up");
  });
});
