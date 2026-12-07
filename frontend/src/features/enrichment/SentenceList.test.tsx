import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { audioRef, occurrence, sentence, TERM_ID } from "@/features/terms/test-data";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { SentenceList } from "./SentenceList";

const AI = sentence(1, { text: "She gave up smoking." });
const OWN = sentence(2, { text: "I won't give up.", origin: "user_written", translation_pt: null });

function renderList(sentences = [AI, OWN], occurrences = [occurrence(1)]) {
  return renderWithRouter(
    <SentenceList termId={TERM_ID} sentences={sentences} occurrences={occurrences} />,
  );
}

describe("SentenceList", () => {
  it("mostra frases da IA, próprias e de contexto, identificadas", async () => {
    await renderList(
      [AI, OWN],
      [occurrence(1, { context_sentence: "Never give up on your dreams." }), occurrence(2)],
    );

    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(3);
    expect(items[0]).toHaveTextContent("She gave up smoking.");
    expect(items[0]).not.toHaveTextContent("sua frase");
    expect(items[1]).toHaveTextContent("I won't give up.sua frase");
    expect(items[2]).toHaveTextContent("Never give up on your dreams.sua frase de contexto");

    // Só a frase da IA tem tradução, revelada ao toque.
    expect(screen.getAllByRole("button", { name: "Mostrar tradução" })).toHaveLength(1);
    await userEvent.setup().click(screen.getByRole("button", { name: "Mostrar tradução" }));
    expect(screen.getByText("Frase 1.")).toBeInTheDocument();
  });

  it("frase da IA só pode ser excluída; a própria pode ser editada e excluída", async () => {
    await renderList();

    expect(
      screen.queryByRole("button", { name: "Editar frase: She gave up smoking." }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Excluir frase: She gave up smoking." }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Editar frase: I won't give up." }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Excluir frase: I won't give up." }),
    ).toBeInTheDocument();
    // Frase de contexto não tem ações aqui: é editada na ocorrência.
    expect(screen.getAllByRole("button", { name: /^Excluir frase/ })).toHaveLength(2);
  });

  it("adiciona frase própria com tradução opcional", async () => {
    let sent: unknown;
    server.use(
      http.post("/api/v1/terms/{term_id}/sentences", async ({ request, response }) => {
        sent = await request.json();
        return response(201).json(sentence(3, { origin: "user_written" }));
      }),
    );
    await renderList([]);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Adicionar frase" }));
    await user.type(screen.getByLabelText("Frase"), "Don't give up now.");
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(await screen.findByText("Frase adicionada.")).toBeInTheDocument();
    expect(sent).toEqual({ text: "Don't give up now.", translation_pt: null });
    expect(screen.getByRole("button", { name: "Adicionar frase" })).toBeInTheDocument();
  });

  it("bloqueia frase vazia no cliente", async () => {
    let called = false;
    server.use(
      http.post("/api/v1/terms/{term_id}/sentences", ({ response }) => {
        called = true;
        return response(201).json(sentence(3));
      }),
    );
    await renderList([]);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Adicionar frase" }));
    await user.type(screen.getByLabelText("Frase"), "   ");
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(screen.getByText("A frase precisa ter de 1 a 300 caracteres.")).toBeInTheDocument();
    expect(called).toBe(false);
  });

  it("mostra o erro do servidor no formulário", async () => {
    server.use(
      http.post("/api/v1/terms/{term_id}/sentences", ({ response }) =>
        response(409).json({ detail: { code: "no_enrichment" } }),
      ),
    );
    await renderList([]);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Adicionar frase" }));
    await user.type(screen.getByLabelText("Frase"), "Hi.");
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(await screen.findByText("Atualize a página e tente novamente.")).toBeInTheDocument();
  });

  it("edita a frase própria", async () => {
    let sent: unknown;
    server.use(
      http.patch(
        "/api/v1/terms/{term_id}/sentences/{sentence_id}",
        async ({ params, request, response }) => {
          sent = { id: params.sentence_id, body: await request.json() };
          return response(200).json({ ...OWN, text: "I will never give up." });
        },
      ),
    );
    await renderList();
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Editar frase: I won't give up." }));
    const field = screen.getByLabelText("Frase");
    await user.clear(field);
    await user.type(field, "I will never give up.");
    await user.type(screen.getByLabelText("Tradução (opcional)"), "Nunca vou desistir.");
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(await screen.findByText("Frase atualizada.")).toBeInTheDocument();
    expect(sent).toEqual({
      id: OWN.id,
      body: { text: "I will never give up.", translation_pt: "Nunca vou desistir." },
    });
  });

  it("exclui frase da IA após confirmar", async () => {
    let deleted: unknown;
    server.use(
      http.delete("/api/v1/terms/{term_id}/sentences/{sentence_id}", ({ params, response }) => {
        deleted = params.sentence_id;
        return response(204).empty();
      }),
    );
    await renderList();
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Excluir frase: She gave up smoking." }));
    const dialog = await screen.findByRole("alertdialog");
    expect(deleted).toBeUndefined();
    await user.click(within(dialog).getByRole("button", { name: "Excluir" }));

    expect(await screen.findByText("Frase excluída.")).toBeInTheDocument();
    expect(deleted).toBe(AI.id);
  });

  it("cada frase tem ouvir e ouvir devagar; a que falhou oferece gerar de novo", async () => {
    await renderList(
      [
        sentence(1, { text: "She gave up smoking.", audio: audioRef(1) }),
        sentence(2, {
          text: "I won't give up.",
          origin: "user_written",
          audio: audioRef(2, "failed"),
        }),
      ],
      [
        occurrence(1, {
          context_sentence: "Never give up.",
          context_audio: audioRef(3, "generating"),
        }),
      ],
    );

    const [ai, own, context] = screen.getAllByRole("listitem").map((item) => within(item));
    if (!ai || !own || !context) throw new Error("itens ausentes");
    expect(ai.getByRole("button", { name: "Ouvir: She gave up smoking." })).not.toHaveAttribute(
      "aria-disabled",
    );
    expect(
      ai.getByRole("button", { name: "Ouvir devagar: She gave up smoking." }),
    ).not.toHaveAttribute("aria-disabled");
    expect(ai.queryByRole("button", { name: "Gerar áudio de novo" })).toBeNull();
    expect(own.getByRole("button", { name: "Ouvir devagar: I won't give up." })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    expect(own.getByRole("button", { name: "Gerar áudio de novo" })).toBeInTheDocument();
    expect(
      context.getByRole("button", { name: "Ouvir: Never give up." }),
    ).toHaveAccessibleDescription("Áudio sendo gerado");
  });
});
