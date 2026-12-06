import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { OTHER_TERM_ID, TERM_ID, termDetail } from "@/features/terms/test-data";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { MergeBanner } from "./MergeBanner";

const PROPOSAL = { id: OTHER_TERM_ID, text: "give up", target_edited: false };
const TERM = termDetail({ text: "gave up", merge_proposal: PROPOSAL });

function renderBanner(proposal = PROPOSAL) {
  return renderWithRouter(
    <MergeBanner term={{ ...TERM, merge_proposal: proposal }} proposal={proposal} />,
    {
      path: `/terms/${TERM_ID}`,
    },
  );
}

async function confirmMerge() {
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "Fundir" }));
  const dialog = await screen.findByRole("alertdialog");
  await user.click(within(dialog).getByRole("button", { name: "Fundir" }));
}

describe("MergeBanner", () => {
  it("mostra a proposta com link para o termo existente", async () => {
    await renderBanner();

    expect(screen.getByText(/Fundir os dois\?/)).toHaveTextContent(
      "Já existe give up. Fundir os dois?",
    );
    expect(screen.getByRole("link", { name: "give up" })).toHaveAttribute(
      "href",
      `/terms/${OTHER_TERM_ID}`,
    );
  });

  it("confirma, funde e vai para o termo sobrevivente", async () => {
    let sent: unknown;
    server.use(
      http.post("/api/v1/terms/{term_id}/merge", async ({ params, request, response }) => {
        sent = { id: params.term_id, body: await request.json() };
        return response(200).json(termDetail({ id: OTHER_TERM_ID, status: "pending" }));
      }),
    );
    const { router } = await renderBanner();
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Fundir" }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent("Fundir gave up em give up?");
    expect(dialog).toHaveTextContent(
      "As ocorrências, as frases próprias e as notas de gave up passam para give up, e gave up é excluído.",
    );
    expect(dialog).not.toHaveTextContent("suas edições");
    await user.click(within(dialog).getByRole("button", { name: "Fundir" }));

    await vi.waitFor(() => {
      expect(router.state.location.pathname).toBe(`/terms/${OTHER_TERM_ID}`);
    });
    expect(sent).toEqual({
      id: TERM_ID,
      body: { target_id: OTHER_TERM_ID, target_text: "give up" },
    });
    expect(await screen.findByText("gave up foi fundido em give up.")).toBeInTheDocument();
  });

  it("avisa que o sobrevivente editado será reprocessado", async () => {
    await renderBanner({ ...PROPOSAL, target_edited: true });

    await userEvent.setup().click(screen.getByRole("button", { name: "Fundir" }));

    expect(await screen.findByRole("alertdialog")).toHaveTextContent(
      "give up será reprocessado e suas edições nele serão substituídas.",
    );
  });

  it("avisa que o progresso de revisão do termo absorvido será descartado", async () => {
    await renderWithRouter(
      <MergeBanner
        term={{
          ...TERM,
          review: {
            card_id: "11111111-1111-4111-8111-111111111111",
            version: 2,
            mastery: "review",
            strength: 3,
            suspended: false,
            lapses: 1,
            due_in_days: 4,
          },
        }}
        proposal={PROPOSAL}
      />,
      { path: `/terms/${TERM_ID}` },
    );

    await userEvent.setup().click(screen.getByRole("button", { name: "Fundir" }));

    expect(await screen.findByRole("alertdialog")).toHaveTextContent(
      "O progresso de revisão de gave up será descartado.",
    );
  });

  it("sem cartão não fala em progresso de revisão", async () => {
    await renderBanner();

    await userEvent.setup().click(screen.getByRole("button", { name: "Fundir" }));

    expect(await screen.findByRole("alertdialog")).not.toHaveTextContent("progresso de revisão");
  });

  it.each([
    ["merge_stale", 409, "Não foi possível fundir: o termo give up mudou. Atualize a página."],
    [
      "notes_overflow",
      422,
      "As notas dos dois termos ultrapassariam 2000 caracteres. Edite as notas antes de fundir.",
    ],
    ["no_merge_proposal", 409, "Não foi possível fundir os termos. Tente novamente."],
  ] as const)("erro %s mostra a mensagem da fusão", async (code, status, message) => {
    server.use(
      http.post("/api/v1/terms/{term_id}/merge", ({ response }) =>
        response(status).json({ detail: { code } }),
      ),
    );
    const { router } = await renderBanner();

    await confirmMerge();

    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(router.state.location.pathname).toBe(`/terms/${TERM_ID}`);
  });

  it("manter separados chama a rota de dispensa", async () => {
    let dismissed: unknown;
    server.use(
      http.post("/api/v1/terms/{term_id}/merge/dismiss", ({ params, response }) => {
        dismissed = params.term_id;
        return response(200).json(termDetail({ text: "gave up", text_confirmed: true }));
      }),
    );
    await renderBanner();

    await userEvent.setup().click(screen.getByRole("button", { name: "Manter separados" }));

    await vi.waitFor(() => {
      expect(dismissed).toBe(TERM_ID);
    });
  });
});
