import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { OccurrenceItem } from "./OccurrenceItem";
import { TermDetail } from "./TermDetail";
import { audioRef, occurrence, TERM_ID, termDetail } from "./test-data";

const OCC = occurrence(1, {
  context_sentence: "Never give up.",
  source_url: "https://example.com/a",
  source_timestamp_seconds: 3725,
});

/** Detalhe com a ocorrência; conta as recargas (invalidação após mutation ou 404). */
function serveDetail() {
  const calls = { count: 0 };
  server.use(
    http.get("/api/v1/terms/{term_id}", ({ response }) => {
      calls.count += 1;
      return response(200).json(termDetail({ occurrences: [OCC] }));
    }),
  );
  return calls;
}

// Renderiza pelo detalhe, que observa a query; sem observador a invalidação não recarrega.
async function renderItem() {
  const result = await renderWithRouter(<TermDetail termId={TERM_ID} />);
  await screen.findByText("Never give up.");
  return result;
}

describe("OccurrenceItem (no detalhe)", () => {
  it("edita a ocorrência enviando os três campos (vazios como null)", async () => {
    serveDetail();
    let sentBody: unknown;
    let sentParams: unknown;
    server.use(
      http.put(
        "/api/v1/terms/{term_id}/occurrences/{occurrence_id}",
        async ({ params, request, response }) => {
          sentParams = params;
          sentBody = await request.json();
          return response(200).json({ ...OCC, context_sentence: null });
        },
      ),
    );
    await renderItem();
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Editar ocorrência" }));
    expect(screen.getByLabelText("Frase de contexto")).toHaveValue("Never give up.");
    expect(screen.getByLabelText("URL da fonte")).toHaveValue("https://example.com/a");
    expect(screen.getByLabelText("Timestamp")).toHaveValue("1:02:05");
    await user.clear(screen.getByLabelText("Frase de contexto"));
    await user.clear(screen.getByLabelText("Timestamp"));
    await user.type(screen.getByLabelText("Timestamp"), "1:30");
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(await screen.findByText("Ocorrência atualizada.")).toBeInTheDocument();
    expect(sentParams).toEqual({ term_id: TERM_ID, occurrence_id: OCC.id });
    expect(sentBody).toEqual({
      context_sentence: null,
      source_url: "https://example.com/a",
      source_timestamp: "1:30",
    });
    expect(screen.queryByLabelText("Timestamp")).not.toBeInTheDocument();
  });

  it("mostra o erro 422 no campo da ocorrência", async () => {
    server.use(
      http.put("/api/v1/terms/{term_id}/occurrences/{occurrence_id}", ({ response }) =>
        response.untyped(
          HttpResponse.json(
            { detail: { code: "invalid_timestamp", field: "source_timestamp" } },
            { status: 422 },
          ),
        ),
      ),
    );
    await renderWithRouter(<OccurrenceItem termId={TERM_ID} occurrence={OCC} />);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Editar ocorrência" }));
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    const message = "Use o formato ss, mm:ss ou h:mm:ss.";
    await screen.findByText(message);
    expect(screen.getByLabelText("Timestamp")).toHaveAccessibleDescription(message);
  });

  it("no 404 da edição avisa e recarrega o detalhe", async () => {
    const detail = serveDetail();
    server.use(
      http.put("/api/v1/terms/{term_id}/occurrences/{occurrence_id}", ({ response }) =>
        response(404).json({ detail: { code: "occurrence_not_found" } }),
      ),
    );
    await renderItem();
    expect(detail.count).toBe(1);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Editar ocorrência" }));
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(await screen.findAllByText("Ocorrência não encontrada.")).not.toHaveLength(0);
    await vi.waitFor(() => {
      expect(detail.count).toBe(2);
    });
  });

  it("exclui a ocorrência após confirmar", async () => {
    serveDetail();
    let deleted: unknown;
    server.use(
      http.delete("/api/v1/terms/{term_id}/occurrences/{occurrence_id}", ({ params, response }) => {
        deleted = params;
        return response(204).empty();
      }),
    );
    await renderItem();
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Excluir ocorrência" }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent("Excluir esta ocorrência?");
    expect(deleted).toBeUndefined();
    await user.click(within(dialog).getByRole("button", { name: "Excluir" }));

    expect(await screen.findByText("Ocorrência excluída.")).toBeInTheDocument();
    expect(deleted).toEqual({ term_id: TERM_ID, occurrence_id: OCC.id });
  });

  it("no 404 da exclusão avisa e recarrega o detalhe", async () => {
    const detail = serveDetail();
    server.use(
      http.delete("/api/v1/terms/{term_id}/occurrences/{occurrence_id}", ({ response }) =>
        response(404).json({ detail: { code: "occurrence_not_found" } }),
      ),
    );
    await renderItem();
    expect(detail.count).toBe(1);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Excluir ocorrência" }));
    await user.click(
      within(await screen.findByRole("alertdialog")).getByRole("button", { name: "Excluir" }),
    );

    expect(await screen.findByText("Ocorrência não encontrada.")).toBeInTheDocument();
    await vi.waitFor(() => {
      expect(detail.count).toBe(2);
    });
  });

  it("frase de contexto com áudio tem ouvir e ouvir devagar", async () => {
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) =>
        response(200).json(termDetail({ occurrences: [{ ...OCC, context_audio: audioRef(1) }] })),
      ),
    );
    await renderItem();

    const item = within(screen.getByRole("listitem"));
    expect(item.getByRole("button", { name: "Ouvir: Never give up." })).not.toHaveAttribute(
      "aria-disabled",
    );
    expect(item.getByRole("button", { name: "Ouvir devagar: Never give up." })).not.toHaveAttribute(
      "aria-disabled",
    );
  });

  it("ocorrência sem áudio (termo sem enriquecimento) não mostra botões", async () => {
    serveDetail();
    await renderItem();

    expect(screen.queryByRole("button", { name: /^Ouvir/ })).toBeNull();
  });
});
