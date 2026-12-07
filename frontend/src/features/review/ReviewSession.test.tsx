import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import type { components } from "@/api/schema";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { REPROCESS_HINT } from "./labels";
import { ReviewSession } from "./ReviewSession";
import { CARD_ID, NO_AUDIO, reviewCard, session, TERM_ID } from "./test-data";

type GradeBody = components["schemas"]["GradeRequest"];

const NEXT = reviewCard({
  card_id: "33333333-3333-4333-8333-333333333333",
  version: 1,
  term: { id: "44444444-4444-4444-8444-444444444444", text: "bank", ipa: null, audio: NO_AUDIO },
  front: { text: "I went to the bank.", highlight: [14, 18], kind: "occurrence", audio: NO_AUDIO },
});

function serveSession(...bodies: ReturnType<typeof session>[]) {
  let calls = 0;
  server.use(
    http.get("/api/v1/review/session", ({ response }) => {
      const body = bodies[Math.min(calls, bodies.length - 1)];
      calls += 1;
      return response(200).json(body ?? session(null));
    }),
  );
  return () => calls;
}

function captureGrade(reply: () => Response) {
  const requests: { cardId: string; body: GradeBody }[] = [];
  server.use(
    http.post("/api/v1/cards/{card_id}/reviews", async ({ request, params, response }) => {
      requests.push({ cardId: params.card_id, body: await request.json() });
      return response.untyped(reply());
    }),
  );
  return requests;
}

const REVIEW_ID = "55555555-5555-4555-8555-555555555555";
const SECOND_REVIEW_ID = "77777777-7777-4777-8777-777777777777";

const gradedOk = () => HttpResponse.json({ review_id: REVIEW_ID, session: session(NEXT) });

function captureSuspend() {
  const requests: { cardId: string; suspended: boolean }[] = [];
  server.use(
    http.patch("/api/v1/cards/{card_id}", async ({ request, params, response }) => {
      const body = await request.json();
      requests.push({ cardId: params.card_id, suspended: body.suspended });
      return response(200).json({
        card_id: params.card_id,
        version: 9,
        mastery: "review",
        strength: 3,
        suspended: true,
        lapses: 0,
        due_in_days: 2,
      });
    }),
  );
  return requests;
}

// O termo também aparece marcado na frase.
const findTerm = (text: string) => screen.findByText(text, { ignore: "mark, script, style" });

async function renderSession() {
  const result = await renderWithRouter(<ReviewSession extend={false} />, { path: "/review" });
  await findTerm("give up");
  return { ...result, user: userEvent.setup() };
}

describe("ReviewSession", () => {
  it("frente mostra o termo e a frase marcada, sem IPA, definição nem botões", async () => {
    serveSession(session(reviewCard()));
    await renderSession();

    expect(screen.getByText("gave up", { selector: "mark" })).toBeInTheDocument();
    expect(screen.queryByText("/ɡɪv ʌp/")).not.toBeInTheDocument();
    expect(screen.queryByText("to stop doing something")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Good/ })).not.toBeInTheDocument();
    expect(screen.getByText("Lembrei na hora, sem esforço.")).toBeInTheDocument();
  });

  it("toque na frente revela o verso na ordem do RF-006", async () => {
    serveSession(session(reviewCard()));
    const { user } = await renderSession();

    await user.click(screen.getByRole("button", { name: /Toque para ver o verso/ }));

    const texts = [
      "to stop doing something",
      "/ɡɪv ʌp/",
      "Outros sentidos de give up",
      "to surrender",
      "They gave up after a long siege.",
      "Ver detalhe do termo",
    ].map((text) => screen.getByText(text));
    for (let i = 1; i < texts.length; i++) {
      const previous = texts[i - 1];
      const current = texts[i];
      if (!previous || !current) throw new Error("texto ausente");
      expect(previous.compareDocumentPosition(current) & Node.DOCUMENT_POSITION_FOLLOWING).toBe(
        Node.DOCUMENT_POSITION_FOLLOWING,
      );
    }
    expect(screen.getByRole("link", { name: "Ver detalhe do termo" })).toHaveAttribute(
      "href",
      "/terms/22222222-2222-4222-8222-222222222222",
    );
    expect(screen.getByRole("button", { name: "Again · 10 min" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hard · 2 d" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Good · 4 d" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Easy · 9 d" })).toBeInTheDocument();
    expect(screen.queryByText(REPROCESS_HINT)).not.toBeInTheDocument();
  });

  it("espaço revela o verso", async () => {
    serveSession(session(reviewCard()));
    const { user } = await renderSession();

    await user.keyboard(" ");

    expect(screen.getByText("to stop doing something")).toBeInTheDocument();
  });

  it("frase da IA sem sentido: tradução da frase, todos os sentidos e a dica", async () => {
    const card = reviewCard({
      front: { text: "Never give up.", highlight: [6, 13], kind: "ai_sentence", audio: NO_AUDIO },
      back: {
        ...reviewCard().back,
        highlighted_sense: null,
        sentence_translation: "Nunca desista.",
        reprocess_hint: true,
      },
    });
    serveSession(session(card));
    const { user } = await renderSession();

    await user.keyboard(" ");

    expect(screen.getByText("Nunca desista.")).toBeInTheDocument();
    expect(screen.getByText(REPROCESS_HINT)).toBeInTheDocument();
    expect(screen.getByText("Sentidos de give up")).toBeInTheDocument();
    expect(screen.queryByText(/Outros sentidos/)).not.toBeInTheDocument();
  });

  it("a tecla 3 envia Good com versão e duração; o próximo cartão vem da resposta", async () => {
    const calls = serveSession(session(reviewCard()));
    const requests = captureGrade(gradedOk);
    const { user } = await renderSession();

    await user.keyboard(" ");
    await user.keyboard("3");

    expect(await findTerm("bank")).toBeInTheDocument();
    expect(requests).toHaveLength(1);
    const [sent] = requests;
    expect(sent?.cardId).toBe(CARD_ID);
    expect(sent?.body).toMatchObject({ rating: "good", version: 3, extend: false });
    expect(Number.isInteger(sent?.body.duration_ms)).toBe(true);
    expect(sent?.body.duration_ms).toBeGreaterThanOrEqual(0);
    expect(calls()).toBe(1);
    // O novo cartão começa pela frente.
    expect(screen.getByRole("button", { name: /Toque para ver o verso/ })).toBeInTheDocument();
  });

  it("as teclas 1 a 4 não fazem nada com a frente à mostra", async () => {
    serveSession(session(reviewCard()));
    const requests = captureGrade(gradedOk);
    const { user } = await renderSession();

    await user.keyboard("1");

    expect(requests).toHaveLength(0);
  });

  it("clique no botão envia a nota", async () => {
    serveSession(session(reviewCard()));
    const requests = captureGrade(gradedOk);
    const { user } = await renderSession();

    await user.keyboard(" ");
    await user.click(screen.getByRole("button", { name: "Again · 10 min" }));

    expect(await findTerm("bank")).toBeInTheDocument();
    expect(requests[0]?.body.rating).toBe("again");
  });

  it("falha de rede mantém o verso aberto com a mensagem", async () => {
    serveSession(session(reviewCard()));
    captureGrade(() => HttpResponse.error());
    const { user } = await renderSession();

    await user.keyboard(" ");
    await user.keyboard("3");

    expect(
      await screen.findByText("Não foi possível salvar a nota. Tente novamente."),
    ).toBeInTheDocument();
    expect(screen.getByText("to stop doing something")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Good · 4 d" })).toBeEnabled();
  });

  it.each([
    ["card_stale", 409, "Este cartão já foi revisado em outra tela. Atualizando…"],
    ["card_not_found", 404, "Este termo foi excluído."],
  ])("%s mostra a mensagem e recarrega a sessão", async (code, status, message) => {
    const calls = serveSession(session(reviewCard()), session(NEXT));
    captureGrade(() => HttpResponse.json({ detail: { code } }, { status }));
    const { user } = await renderSession();

    await user.keyboard(" ");
    await user.keyboard("3");

    expect(await screen.findByText(message)).toBeInTheDocument();
    expect(await findTerm("bank")).toBeInTheDocument();
    expect(calls()).toBe(2);
  });

  it("desfazer volta o mesmo cartão pela frente e o botão some", async () => {
    serveSession(session(reviewCard()));
    captureGrade(gradedOk);
    const undone: { reviewId: string; extend: boolean | undefined }[] = [];
    server.use(
      http.post("/api/v1/reviews/{review_id}/undo", async ({ request, params, response }) => {
        const body = await request.json();
        undone.push({ reviewId: params.review_id, extend: body.extend });
        return response(200).json(session(reviewCard({ version: 5 })));
      }),
    );
    const { user } = await renderSession();
    expect(screen.queryByRole("button", { name: "Desfazer" })).not.toBeInTheDocument();

    await user.keyboard(" ");
    await user.keyboard("3");
    await findTerm("bank");
    await user.click(screen.getByRole("button", { name: "Desfazer" }));

    expect(await findTerm("give up")).toBeInTheDocument();
    expect(undone).toEqual([{ reviewId: REVIEW_ID, extend: false }]);
    expect(screen.getByRole("button", { name: /Toque para ver o verso/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Desfazer" })).not.toBeInTheDocument();
  });

  it("nova nota troca a nota que o desfazer desfaz", async () => {
    const third = reviewCard({
      card_id: "66666666-6666-4666-8666-666666666666",
      term: { id: TERM_ID, text: "run out", ipa: null, audio: NO_AUDIO },
      front: null,
    });
    serveSession(session(reviewCard()));
    let graded = 0;
    server.use(
      http.post("/api/v1/cards/{card_id}/reviews", ({ response }) => {
        graded += 1;
        return response(200).json(
          graded === 1
            ? { review_id: REVIEW_ID, session: session(NEXT) }
            : { review_id: SECOND_REVIEW_ID, session: session(third) },
        );
      }),
    );
    const undone: string[] = [];
    server.use(
      http.post("/api/v1/reviews/{review_id}/undo", ({ params, response }) => {
        undone.push(params.review_id);
        return response(200).json(session(NEXT));
      }),
    );
    const { user } = await renderSession();

    await user.keyboard(" ");
    await user.keyboard("3");
    await findTerm("bank");
    await user.keyboard(" ");
    await user.keyboard("3");
    await findTerm("run out");
    await user.click(screen.getByRole("button", { name: "Desfazer" }));

    await findTerm("bank");
    expect(undone).toEqual([SECOND_REVIEW_ID]);
  });

  it("desfazer indisponível avisa, recarrega e esconde o botão", async () => {
    const calls = serveSession(session(reviewCard()), session(NEXT));
    captureGrade(gradedOk);
    server.use(
      http.post("/api/v1/reviews/{review_id}/undo", ({ response }) =>
        response.untyped(
          HttpResponse.json({ detail: { code: "undo_unavailable" } }, { status: 409 }),
        ),
      ),
    );
    const { user } = await renderSession();

    await user.keyboard(" ");
    await user.keyboard("3");
    await findTerm("bank");
    await user.click(screen.getByRole("button", { name: "Desfazer" }));

    expect(await screen.findByText("Não é mais possível desfazer esta nota.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Desfazer" })).not.toBeInTheDocument();
    expect(calls()).toBe(2);
  });

  it("suspender exige abrir o menu e avança para o próximo cartão", async () => {
    const calls = serveSession(session(reviewCard()), session(NEXT));
    const patched = captureSuspend();
    const { user } = await renderSession();
    expect(screen.queryByRole("button", { name: "Suspender cartão" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Mais opções" }));
    await user.click(screen.getByRole("button", { name: "Suspender cartão" }));

    expect(await findTerm("bank")).toBeInTheDocument();
    expect(patched).toEqual([{ cardId: CARD_ID, suspended: true }]);
    expect(calls()).toBe(2);
  });

  it("cartão problemático mostra o aviso com os lapsos e permite suspender", async () => {
    serveSession(session(reviewCard({ leech: { lapses: 6 } })), session(NEXT));
    const patched = captureSuspend();
    const { user } = await renderSession();

    await user.keyboard(" ");
    expect(
      screen.getByText(
        "Você esqueceu este termo 6 vezes. Que tal rever a definição, adicionar contexto ou suspender?",
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Abrir o termo" })).toHaveAttribute(
      "href",
      `/terms/${TERM_ID}`,
    );

    await user.click(screen.getByRole("button", { name: "Suspender" }));
    expect(await findTerm("bank")).toBeInTheDocument();
    expect(patched).toHaveLength(1);
  });

  it("sem leech não há aviso", async () => {
    serveSession(session(reviewCard()));
    const { user } = await renderSession();

    await user.keyboard(" ");

    expect(screen.queryByText(/Você esqueceu este termo/)).not.toBeInTheDocument();
  });

  it("sessão sem cartão mostra o resumo do dia e a previsão", async () => {
    serveSession(
      session(null, { done_reviews: 12, done_new: 3, tomorrow_reviews: 18, tomorrow_new: 10 }),
    );
    await renderWithRouter(<ReviewSession extend={false} />, { path: "/review" });

    expect(await screen.findByRole("heading", { name: "Sessão concluída" })).toBeInTheDocument();
    expect(screen.getByText("12 revisões e 3 novos hoje")).toBeInTheDocument();
    expect(screen.getByText("Amanhã: ~18 revisões + até 10 novos")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Continuar revisando/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Desfazer" })).not.toBeInTheDocument();
  });

  it("com vencidas além do limite, o resumo oferece continuar com extend", async () => {
    serveSession(session(null, { beyond_limit: 12 }));
    const { router, user } = {
      ...(await renderWithRouter(<ReviewSession extend={false} />, { path: "/review" })),
      user: userEvent.setup(),
    };

    await user.click(
      await screen.findByRole("link", { name: "Continuar revisando (12 restantes)" }),
    );

    expect(router.state.location.pathname).toBe("/review");
    expect(router.state.location.search).toEqual({ extend: true });
  });

  it("o desfazer continua disponível no resumo", async () => {
    serveSession(session(reviewCard()));
    captureGrade(() => HttpResponse.json({ review_id: REVIEW_ID, session: session(null) }));
    const { user } = await renderSession();

    await user.keyboard(" ");
    await user.keyboard("3");

    expect(await screen.findByRole("heading", { name: "Sessão concluída" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Desfazer" })).toBeInTheDocument();
  });
});
