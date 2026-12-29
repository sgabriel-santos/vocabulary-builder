import type { QueryClient } from "@tanstack/react-query";
import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";
import type { MockInstance } from "vitest";

import { queryClient } from "@/api/query-client";
import type { components } from "@/api/schema";
import { audioPlayer } from "@/features/audio/audio-player";
import { resetPrefetchedAudio } from "@/features/audio/prefetch";
import { defaultSettings, http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { REPROCESS_HINT } from "./labels";
import { hasOpenAnswer } from "./open-answer";
import { ReviewSession } from "./ReviewSession";
import { CARD_ID, NO_AUDIO, recognitionCard, reviewCard, session, TERM_ID } from "./test-data";

type GradeBody = components["schemas"]["GradeRequest"];

const NEXT = reviewCard({
  card_id: "33333333-3333-4333-8333-333333333333",
  version: 1,
  term: {
    id: "44444444-4444-4444-8444-444444444444",
    text: "bank",
    language: "en",
    pronunciation: null,
    speech_level: null,
    speech_forms: null,
    audio: NO_AUDIO,
  },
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

async function renderSession(client?: QueryClient) {
  const result = await renderWithRouter(<ReviewSession extend={false} />, {
    path: "/review",
    queryClient: client,
  });
  await findTerm("give up");
  return { ...result, user: userEvent.setup() };
}

describe("ReviewSession", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    queryClient.clear();
  });

  it("frente mostra o termo e a frase marcada, sem IPA, definição nem botões", async () => {
    serveSession(session(reviewCard()));
    await renderSession();

    expect(screen.getByText("gave up", { selector: "mark" })).toBeInTheDocument();
    expect(screen.queryByText("/ɡɪv ʌp/")).not.toBeInTheDocument();
    expect(screen.queryByText("to stop doing something")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Good/ })).not.toBeInTheDocument();
    // A legenda das notas fica no menu (RF-011).
    expect(screen.queryByText("Lembrei na hora, sem esforço.")).not.toBeInTheDocument();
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
      "Ver termo completo",
    ].map((text) => screen.getByText(text));
    for (let i = 1; i < texts.length; i++) {
      const previous = texts[i - 1];
      const current = texts[i];
      if (!previous || !current) throw new Error("texto ausente");
      expect(previous.compareDocumentPosition(current) & Node.DOCUMENT_POSITION_FOLLOWING).toBe(
        Node.DOCUMENT_POSITION_FOLLOWING,
      );
    }
    expect(screen.getByRole("link", { name: "Ver termo completo" })).toHaveAttribute(
      "href",
      "/terms/22222222-2222-4222-8222-222222222222",
    );
    expect(screen.getByRole("button", { name: "Again · 10 min" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Hard · 2 d" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Good · 4 d" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Easy · 9 d" })).toBeInTheDocument();
    expect(screen.queryByText(REPROCESS_HINT)).not.toBeInTheDocument();
  });

  it("com a resposta na tela, o app não pode recarregar sozinho", async () => {
    serveSession(session(reviewCard()));
    const { user, unmount } = await renderSession();
    expect(hasOpenAnswer()).toBe(false);

    await user.keyboard(" ");
    expect(hasOpenAnswer()).toBe(true);

    unmount();
    expect(hasOpenAnswer()).toBe(false);
  });

  it("espaço revela o verso", async () => {
    serveSession(session(reviewCard()));
    const { user } = await renderSession();

    await user.keyboard(" ");

    expect(screen.getByText("to stop doing something")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Good/ })).toHaveAttribute("data-filled", "true");
    expect(screen.getByRole("button", { name: /Hard/ })).not.toHaveAttribute("data-filled");
  });

  it("frase da IA sem sentido: tradução da frase, todos os sentidos e a dica", async () => {
    const card = reviewCard({
      front: { text: "Never give up.", highlight: [6, 13], kind: "ai_sentence", audio: NO_AUDIO },
      back: {
        ...recognitionCard().back,
        highlighted_sense: null,
        sentence_translation: "Nunca desista.",
        reprocess_hint: true,
      },
    });
    serveSession(session(card));
    const { user } = await renderSession();
    expect(screen.queryByText("Nunca desista.")).not.toBeInTheDocument();

    await user.keyboard(" ");

    // Uma vez só, junto da frase.
    expect(screen.getByText("Nunca desista.").parentElement).toHaveTextContent("Never give up.");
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

  it("tempo limite na nota: não repete, mantém o verso e o novo toque recarrega", async () => {
    serveSession(session(reviewCard()));
    let attempts = 0;
    server.use(
      http.post("/api/v1/cards/{card_id}/reviews", async ({ response }) => {
        attempts += 1;
        if (attempts === 1) await new Promise<never>(() => undefined);
        // A primeira nota foi gravada apesar do tempo limite.
        return response.untyped(
          HttpResponse.json({ detail: { code: "card_stale" } }, { status: 409 }),
        );
      }),
    );
    // Com as opções do app, para valer o padrão de não repetir escritas.
    queryClient.clear();
    const { user } = await renderSession(queryClient);
    const timeout = AbortSignal.timeout.bind(AbortSignal);
    vi.spyOn(AbortSignal, "timeout").mockImplementation(() => timeout(200));

    await user.keyboard(" ");
    await user.keyboard("3");

    expect(
      await screen.findByText("Não foi possível salvar a nota. Tente novamente."),
    ).toBeInTheDocument();
    expect(screen.getByText("to stop doing something")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Good · 4 d" })).toBeEnabled();
    expect(attempts).toBe(1);

    // A recarga fica presa até as mensagens serem conferidas.
    let reload: () => void = () => undefined;
    const held = new Promise<void>((resolve) => (reload = resolve));
    server.use(
      http.get("/api/v1/review/session", async ({ response }) => {
        await held;
        return response(200).json(session(NEXT));
      }),
    );
    await user.keyboard("3");

    expect(
      await screen.findByText("Este cartão já foi revisado em outra tela. Atualizando…"),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("Não foi possível salvar a nota. Tente novamente."),
    ).not.toBeInTheDocument();
    reload();
    expect(await findTerm("bank")).toBeInTheDocument();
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
      term: {
        id: TERM_ID,
        text: "run out",
        language: "en",
        pronunciation: null,
        speech_level: null,
        speech_forms: null,
        audio: NO_AUDIO,
      },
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
    expect(screen.queryByRole("menuitem", { name: "Suspender cartão" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Mais opções" }));
    await user.click(await screen.findByRole("menuitem", { name: "Suspender cartão" }));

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

  it("sessão sem cartão mostra o que foi feito e a previsão", async () => {
    serveSession(
      session(null, {
        done_reviews: 12,
        done_new: 3,
        tomorrow_reviews: 18,
        tomorrow_new: 10,
        has_any_card: true,
        goal: { done: 15, total: 15, remaining: 0, beyond: 0 },
      }),
    );
    await renderWithRouter(<ReviewSession extend={false} />, { path: "/review" });

    expect(await screen.findByRole("heading", { name: "Tudo em dia!" })).toBeInTheDocument();
    expect(
      screen.getByText("Você já fez os 15 cartões de hoje. Amanhã voltam cerca de 28."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Continuar revisando/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Desfazer" })).not.toBeInTheDocument();
  });

  it("com vencidas além do limite, o resumo oferece continuar com extend", async () => {
    serveSession(
      session(null, {
        has_any_card: true,
        goal: { done: 100, total: 100, remaining: 0, beyond: 12 },
      }),
    );
    const { router, user } = {
      ...(await renderWithRouter(<ReviewSession extend={false} />, { path: "/review" })),
      user: userEvent.setup(),
    };

    await user.click(await screen.findByRole("link", { name: "Continuar revisando · 12" }));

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

describe("ReviewSession — áudio", () => {
  type AudioRef = components["schemas"]["AudioRefOut"];
  const ready = (clipId: string): AudioRef => ({ status: "ready", clip_id: clipId });

  const [firstSense, secondSense] = recognitionCard().back.senses;
  if (!firstSense || !secondSense) throw new Error("sentidos ausentes");

  const AUDIO_CARD = reviewCard({
    term: {
      id: TERM_ID,
      text: "give up",
      language: "en",
      pronunciation: "/ɡɪv ʌp/",
      speech_level: null,
      speech_forms: null,
      audio: ready("term"),
    },
    front: {
      text: "She gave up smoking.",
      highlight: [4, 11],
      kind: "occurrence",
      audio: ready("front"),
    },
    back: {
      ...recognitionCard().back,
      senses: [
        firstSense,
        {
          ...secondSense,
          example: {
            text: "They gave up after a long siege.",
            translation_pt: "Eles se renderam.",
            audio: ready("example"),
          },
        },
      ],
    },
  });
  const AUDIO_NEXT = reviewCard({
    card_id: "33333333-3333-4333-8333-333333333333",
    version: 1,
    term: {
      id: "44444444-4444-4444-8444-444444444444",
      text: "bank",
      language: "en",
      pronunciation: null,
      speech_level: null,
      speech_forms: null,
      audio: ready("t2"),
    },
    front: {
      text: "I went to the bank.",
      highlight: [14, 18],
      kind: "occurrence",
      audio: NO_AUDIO,
    },
  });

  let play: MockInstance<HTMLMediaElement["play"]>;

  beforeEach(() => {
    resetPrefetchedAudio();
    play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
    vi.spyOn(HTMLMediaElement.prototype, "pause").mockReturnValue(undefined);
  });
  afterEach(() => {
    // Desmonta antes de restaurar o `pause` (a desmontagem para o áudio).
    cleanup();
    audioPlayer.stop();
    vi.restoreAllMocks();
  });

  function captureAudioFetches() {
    const fetched: string[] = [];
    server.use(
      http.get("/api/v1/audio/{clip_id}", ({ params, response }) => {
        fetched.push(params.clip_id);
        return response.untyped(new HttpResponse(new Uint8Array([0xff]), { status: 200 }));
      }),
    );
    return fetched;
  }

  function serveSettings(autoplay: { autoplay_term: boolean; autoplay_sentence: boolean }) {
    server.use(
      http.get("/api/v1/settings", ({ response }) =>
        response(200).json({ ...defaultSettings(), ...autoplay }),
      ),
    );
  }

  it("botões na frente e no verso; tocar não revela o verso", async () => {
    serveSession(session(AUDIO_CARD));
    const { user } = await renderSession();
    const playSpy = vi.spyOn(audioPlayer, "play");

    await user.click(screen.getByRole("button", { name: "Ouvir: give up" }));
    await user.click(screen.getByRole("button", { name: "Ouvir devagar: She gave up smoking." }));

    expect(screen.queryByText("to stop doing something")).not.toBeInTheDocument();
    expect(playSpy).toHaveBeenNthCalledWith(1, "/api/v1/audio/term", expect.anything());
    expect(playSpy).toHaveBeenNthCalledWith(
      2,
      "/api/v1/audio/front",
      expect.objectContaining({ rate: 0.75 }),
    );

    await user.keyboard(" ");

    expect(screen.getByText("to stop doing something")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ouvir: give up" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Ouvir: She gave up smoking." })).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Ouvir: They gave up after a long siege." }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Ouvir devagar: They gave up after a long siege." }),
    ).toBeInTheDocument();
  });

  it("espaço num botão de áudio focado pelo Tab toca sem revelar o verso", async () => {
    serveSession(session(AUDIO_CARD));
    const { user } = await renderSession();
    const playSpy = vi.spyOn(audioPlayer, "play");
    const button = screen.getByRole("button", { name: "Ouvir: give up" });

    while (document.activeElement !== button) await user.tab();
    await user.keyboard(" ");

    expect(playSpy).toHaveBeenCalledWith("/api/v1/audio/term", expect.anything());
    expect(screen.queryByText("to stop doing something")).not.toBeInTheDocument();
  });

  it("as teclas continuam valendo depois de tocar um áudio", async () => {
    serveSession(session(AUDIO_CARD));
    const requests = captureGrade(gradedOk);
    const { user } = await renderSession();

    await user.click(screen.getByRole("button", { name: "Ouvir: give up" }));
    await user.keyboard(" ");
    await user.click(
      screen.getByRole("button", { name: "Ouvir: They gave up after a long siege." }),
    );
    await user.keyboard("3");

    expect(await findTerm("bank")).toBeInTheDocument();
    expect(requests[0]?.body.rating).toBe("good");
  });

  it("aquece os áudios do cartão e do próximo provável a cada resposta", async () => {
    const fetched = captureAudioFetches();
    serveSession({ ...session(AUDIO_CARD), upcoming_audio: [ready("t2"), ready("f2")] });
    captureGrade(() =>
      HttpResponse.json({
        review_id: REVIEW_ID,
        session: { ...session(AUDIO_NEXT), upcoming_audio: [ready("t3")] },
      }),
    );
    const { user } = await renderSession();

    await vi.waitFor(() => {
      expect(fetched).toEqual(["term", "front", "example", "t2", "f2"]);
    });

    await user.keyboard(" ");
    await user.keyboard("3");
    await findTerm("bank");

    await vi.waitFor(() => {
      expect(fetched).toEqual(["term", "front", "example", "t2", "f2", "t3"]);
    });
  });

  it("autoplay desligado (padrão) não toca", async () => {
    serveSession(session(AUDIO_CARD));
    await renderSession();
    // A consulta das configurações termina depois da sessão.
    await new Promise((resolve) => setTimeout(resolve, 50));

    expect(play).not.toHaveBeenCalled();
  });

  it("autoplay ligado toca o termo quando a frente aparece, e de novo no próximo cartão", async () => {
    serveSettings({ autoplay_term: true, autoplay_sentence: false });
    serveSession(session(AUDIO_CARD));
    captureGrade(() => HttpResponse.json({ review_id: REVIEW_ID, session: session(AUDIO_NEXT) }));
    const playSpy = vi.spyOn(audioPlayer, "play");
    const { user } = await renderSession();

    await vi.waitFor(() => {
      expect(playSpy).toHaveBeenCalledWith("/api/v1/audio/term", expect.anything());
    });
    await user.keyboard(" ");
    expect(playSpy).toHaveBeenCalledOnce();

    await user.keyboard("3");
    await findTerm("bank");

    await vi.waitFor(() => {
      expect(playSpy).toHaveBeenLastCalledWith("/api/v1/audio/t2", expect.anything());
    });
  });

  it("autoplay bloqueado pelo navegador não mostra mensagem", async () => {
    play.mockRejectedValue(new DOMException("blocked", "NotAllowedError"));
    serveSettings({ autoplay_term: true, autoplay_sentence: true });
    serveSession(session(AUDIO_CARD));
    await renderSession();

    await vi.waitFor(() => {
      expect(play).toHaveBeenCalled();
    });
    await new Promise((resolve) => setTimeout(resolve, 50));

    expect(screen.queryByText("Não foi possível tocar o áudio.")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Toque para ver o verso/ })).toBeInTheDocument();
  });

  it("trocar de cartão interrompe o áudio", async () => {
    serveSession(session(AUDIO_CARD));
    captureGrade(gradedOk);
    const { user } = await renderSession();
    const stop = vi.spyOn(audioPlayer, "stop");

    await user.keyboard(" ");
    await user.click(screen.getByRole("button", { name: "Ouvir: give up" }));
    expect(audioPlayer.getNowPlaying()?.url).toBe("/api/v1/audio/term");

    await user.keyboard("3");
    await findTerm("bank");

    expect(stop).toHaveBeenCalled();
    expect(audioPlayer.getNowPlaying()).toBeNull();
  });
});
