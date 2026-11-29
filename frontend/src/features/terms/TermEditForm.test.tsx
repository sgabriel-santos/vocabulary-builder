import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { TermEditForm } from "./TermEditForm";
import { OTHER_TERM_ID, TERM_ID, termDetail } from "./test-data";

describe("TermEditForm", () => {
  it("vem preenchido e envia texto e notas (notas vazias como null)", async () => {
    let sentBody: unknown;
    server.use(
      http.patch("/api/v1/terms/{term_id}", async ({ params, request, response }) => {
        expect(params.term_id).toBe(TERM_ID);
        sentBody = await request.json();
        return response(200).json(termDetail({ text: "give in" }));
      }),
    );
    const onDone = vi.fn();
    await renderWithRouter(
      <TermEditForm term={termDetail({ notes: "desistir" })} onDone={onDone} />,
    );
    const user = userEvent.setup();

    expect(screen.getByLabelText("Termo")).toHaveValue("give up");
    expect(screen.getByLabelText("Notas")).toHaveValue("desistir");
    await user.clear(screen.getByLabelText("Termo"));
    await user.type(screen.getByLabelText("Termo"), "give in");
    await user.clear(screen.getByLabelText("Notas"));
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    await vi.waitFor(() => {
      expect(onDone).toHaveBeenCalled();
    });
    expect(sentBody).toEqual({ term: "give in", notes: null });
  });

  it("no 409 mostra 'Já existe o termo Y.' com link para ele", async () => {
    server.use(
      http.patch("/api/v1/terms/{term_id}", ({ response }) =>
        response(409).json({
          detail: { code: "term_conflict", existing_term: { id: OTHER_TERM_ID, text: "give in" } },
        }),
      ),
    );
    const onDone = vi.fn();
    await renderWithRouter(<TermEditForm term={termDetail()} onDone={onDone} />);
    const user = userEvent.setup();

    await user.clear(screen.getByLabelText("Termo"));
    await user.type(screen.getByLabelText("Termo"), "Give in!");
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Já existe o termo give in.");
    expect(screen.getByRole("link", { name: "give in" })).toHaveAttribute(
      "href",
      `/terms/${OTHER_TERM_ID}`,
    );
    expect(onDone).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Termo")).toHaveValue("Give in!");
  });

  it.each([
    [{ code: "term_required", field: "term" }, "Termo", "Informe o termo."],
    [{ code: "too_long", field: "notes", max: 2000 }, "Notas", "Notas aceita até 2000 caracteres."],
  ])("mostra o erro 422 %o no campo %s", async (detail, label, message) => {
    server.use(
      http.patch("/api/v1/terms/{term_id}", ({ response }) =>
        response.untyped(HttpResponse.json({ detail }, { status: 422 })),
      ),
    );
    await renderWithRouter(<TermEditForm term={termDetail()} onDone={vi.fn()} />);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Salvar" }));

    await screen.findByText(message);
    const input = screen.getByLabelText(label);
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAccessibleDescription(message);
  });

  it("mostra 'Termo não encontrado.' se o termo foi excluído em outra aba", async () => {
    server.use(
      http.patch("/api/v1/terms/{term_id}", ({ response }) =>
        response(404).json({ detail: { code: "term_not_found" } }),
      ),
    );
    await renderWithRouter(<TermEditForm term={termDetail()} onDone={vi.fn()} />);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Termo não encontrado.");
  });

  it("cancelar não envia nada", async () => {
    const onDone = vi.fn();
    await renderWithRouter(<TermEditForm term={termDetail()} onDone={onDone} />);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Cancelar" }));

    expect(onDone).toHaveBeenCalled();
  });
});
