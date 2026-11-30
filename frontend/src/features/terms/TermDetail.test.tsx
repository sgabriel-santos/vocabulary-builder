import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { TermDetail } from "./TermDetail";
import { occurrence, TERM_ID, termDetail } from "./test-data";

const PATH = `/terms/${TERM_ID}`;

describe("TermDetail", () => {
  it("mostra texto, notas e ocorrências com fonte, timestamp e data", async () => {
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) =>
        response(200).json(
          termDetail({
            notes: "linha 1\nlinha 2",
            occurrences: [
              occurrence(1, {
                original_text: "Give up!",
                context_sentence: "Never give up.",
                source_url: "https://www.youtube.com/watch?v=abc",
                source_timestamp_seconds: 222,
              }),
              occurrence(2, { original_text: "giving up" }),
            ],
          }),
        ),
      ),
    );
    await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

    expect(await screen.findByRole("heading", { name: "give up" })).toBeInTheDocument();
    expect(screen.getByText(/linha 1/)).toHaveTextContent("linha 1 linha 2");
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(2);
    const [newest, oldest] = items;
    expect(newest).toHaveTextContent("Give up!");
    expect(oldest).toHaveTextContent("giving up");
    const first = within(screen.getByText("Give up!").closest("li") ?? document.body);
    expect(first.getByText("Never give up.")).toBeInTheDocument();
    const source = first.getByRole("link", { name: "https://www.youtube.com/watch?v=abc" });
    expect(source).toHaveAttribute("target", "_blank");
    expect(source).toHaveAttribute("rel", "noopener noreferrer");
    expect(first.getByText("em 3:42")).toBeInTheDocument();
    expect(first.getByText(/Capturado em 05\/03\/2026/)).toBeInTheDocument();
  });

  it("mostra termo sem ocorrências", async () => {
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) => response(200).json(termDetail())),
    );
    await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

    expect(await screen.findByText("Nenhuma ocorrência.")).toBeInTheDocument();
  });

  it("mostra 'Termo não encontrado.' com link para a lista no 404", async () => {
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) =>
        response(404).json({ detail: { code: "term_not_found" } }),
      ),
    );
    await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

    expect(await screen.findByText("Termo não encontrado.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Voltar para a lista" })).toHaveAttribute("href", "/");
  });

  it("mostra erro com nova tentativa quando a carga falha", async () => {
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) =>
        response.untyped(HttpResponse.json({ detail: "boom" }, { status: 500 })),
      ),
    );
    await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível carregar o termo.",
    );
    expect(screen.getByRole("button", { name: "Tentar novamente" })).toBeInTheDocument();
  });

  it("exclui o termo após confirmar com nome e contagem e volta para a lista", async () => {
    let deleted = false;
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) =>
        response(200).json(termDetail({ occurrences: [occurrence(1), occurrence(2)] })),
      ),
      http.delete("/api/v1/terms/{term_id}", ({ params, response }) => {
        deleted = params.term_id === TERM_ID;
        return response(204).empty();
      }),
    );
    const { router } = await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Excluir termo" }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent("Excluir give up e suas 2 ocorrências?");
    expect(deleted).toBe(false);
    await user.click(within(dialog).getByRole("button", { name: "Excluir" }));

    await vi.waitFor(() => {
      expect(router.state.location.pathname).toBe("/");
    });
    expect(deleted).toBe(true);
    expect(await screen.findByText("Termo excluído.")).toBeInTheDocument();
  });

  it("cancelar a confirmação não exclui o termo", async () => {
    let deleted = false;
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) =>
        response(200).json(termDetail({ occurrences: [occurrence(1)] })),
      ),
      http.delete("/api/v1/terms/{term_id}", ({ response }) => {
        deleted = true;
        return response(204).empty();
      }),
    );
    await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Excluir termo" }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent("Excluir give up e sua 1 ocorrência?");
    await user.click(within(dialog).getByRole("button", { name: "Cancelar" }));

    await vi.waitFor(() => {
      expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    });
    expect(deleted).toBe(false);
  });

  it("abre o formulário de edição no lugar e volta ao salvar", async () => {
    let current = termDetail({ notes: "antiga" });
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) => response(200).json(current)),
      http.patch("/api/v1/terms/{term_id}", ({ response }) => {
        current = termDetail({ text: "Give up", notes: "nova" });
        return response(200).json(current);
      }),
    );
    await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Editar termo" }));
    const term = screen.getByLabelText("Termo");
    await user.clear(term);
    await user.type(term, "Give up");
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(await screen.findByRole("heading", { name: "Give up" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Termo")).not.toBeInTheDocument();
    expect(await screen.findByText("Termo atualizado.")).toBeInTheDocument();
  });
});
