import { cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import type { components } from "@/api/schema";
import { audioPlayer } from "@/features/audio/audio-player";
import { soundEffects } from "@/features/audio/sound-effects";
import { defaultSettings, http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { ReviewSession } from "./ReviewSession";
import {
  CARD_ID,
  listeningCard,
  multipleChoiceCard,
  NO_AUDIO,
  recognitionCard,
  revealResponse,
  reviewCard,
  session,
} from "./test-data";

type GradeBody = components["schemas"]["GradeRequest"];
type RevealBody =
  | components["schemas"]["RevealChoiceRequest"]
  | components["schemas"]["RevealListeningRequest"]
  | components["schemas"]["RevealSwitchRequest"]
  | components["schemas"]["RevealGapRequest"];

const REVIEW_ID = "55555555-5555-4555-8555-555555555555";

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

function captureReveal(reply: (body: RevealBody) => Response) {
  const requests: RevealBody[] = [];
  server.use(
    http.post("/api/v1/cards/{card_id}/exercise/reveal", async ({ request, response }) => {
      const body = await request.json();
      requests.push(body);
      return response.untyped(reply(body));
    }),
  );
  return requests;
}

function captureGrade() {
  const requests: GradeBody[] = [];
  server.use(
    http.post("/api/v1/cards/{card_id}/reviews", async ({ request, response }) => {
      requests.push(await request.json());
      return response.untyped(HttpResponse.json({ review_id: REVIEW_ID, session: session(null) }));
    }),
  );
  return requests;
}

const ok = (overrides: Partial<components["schemas"]["ExerciseRevealResponse"]>) => () =>
  HttpResponse.json(revealResponse(overrides));

function shortenTimeouts() {
  const timeout = AbortSignal.timeout.bind(AbortSignal);
  vi.spyOn(AbortSignal, "timeout").mockImplementation(() => timeout(200));
}

async function render(findText: string | RegExp = "give up") {
  const result = await renderWithRouter(<ReviewSession extend={false} />, { path: "/review" });
  await screen.findByText(findText, { ignore: "mark, script, style" });
  return { ...result, user: userEvent.setup() };
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("múltipla escolha", () => {
  it("mostra o termo, a frase e as 4 opções, sem verso nem botões de nota", async () => {
    serveSession(session(multipleChoiceCard()));
    await render();

    expect(screen.getByText("Qual é o significado?")).toBeInTheDocument();
    for (const option of ["desistir", "render-se", "levantar", "esperar"]) {
      expect(screen.getByRole("button", { name: option })).toBeEnabled();
    }
    expect(screen.queryByText("to stop doing something")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Good/ })).not.toBeInTheDocument();
  });

  it("acerto: opção verde, verso e sugerida Good", async () => {
    serveSession(session(multipleChoiceCard()));
    const reveals = captureReveal(ok({ correct_index: 0, suggested_rating: "good" }));
    const { user } = await render();

    await user.click(screen.getByRole("button", { name: "desistir" }));

    expect(await screen.findByText("to stop doing something")).toBeInTheDocument();
    expect(reveals[0]).toEqual({ kind: "choice", choice_index: 0, version: 3 });
    expect(screen.getByRole("button", { name: "desistir" })).toHaveAttribute(
      "data-result",
      "correct",
    );
    expect(screen.getByRole("button", { name: "desistir" })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Good.*sugerida/ })).toHaveAttribute(
      "data-suggested",
      "true",
    );
  });

  it("a tradução aparece junto da frase só depois da resposta", async () => {
    serveSession(session(multipleChoiceCard()));
    captureReveal(
      ok({
        correct_index: 0,
        back: { ...recognitionCard().back, sentence_translation: "Ela parou de fumar." },
      }),
    );
    const { user } = await render();
    expect(screen.queryByText("Ela parou de fumar.")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "desistir" }));

    const translation = await screen.findByText("Ela parou de fumar.");
    expect(translation.parentElement).toHaveTextContent("She gave up smoking.");
  });

  it("com sugestão, só a sugerida fica preenchida", async () => {
    serveSession(session(multipleChoiceCard()));
    captureReveal(ok({ correct_index: 0, suggested_rating: "hard" }));
    const { user } = await render();

    await user.click(screen.getByRole("button", { name: "desistir" }));

    await screen.findByText("to stop doing something");
    expect(screen.getByRole("button", { name: /Hard.*sugerida/ })).toHaveAttribute(
      "data-filled",
      "true",
    );
    expect(screen.getByRole("button", { name: /Good/ })).not.toHaveAttribute("data-filled");
  });

  it("erro: escolhida vermelha, certa verde e sugerida Again", async () => {
    serveSession(session(multipleChoiceCard()));
    captureReveal(ok({ correct_index: 0, suggested_rating: "again" }));
    const { user } = await render();

    await user.click(screen.getByRole("button", { name: "levantar" }));

    await screen.findByText("to stop doing something");
    expect(screen.getByRole("button", { name: "levantar" })).toHaveAttribute(
      "data-result",
      "wrong",
    );
    expect(screen.getByRole("button", { name: "desistir" })).toHaveAttribute(
      "data-result",
      "correct",
    );
    const again = screen.getByRole("button", { name: /Again.*sugerida/ });
    expect(again).toHaveClass("shadow-[0_3px_0_var(--destructive-strong)]");
    expect(again).not.toHaveClass("shadow-[0_3px_0_var(--primary-strong)]");
  });

  it("Enter registra a sugerida e envia o exercício com choice_index", async () => {
    serveSession(session(multipleChoiceCard()));
    captureReveal(ok({ correct_index: 0, suggested_rating: "good" }));
    const grades = captureGrade();
    const { user } = await render();

    await user.click(screen.getByRole("button", { name: "desistir" }));
    await screen.findByText("to stop doing something");
    await user.keyboard("{Enter}");

    await vi.waitFor(() => {
      expect(grades).toHaveLength(1);
    });
    expect(grades[0]).toMatchObject({
      rating: "good",
      exercise: { presented: "multiple_choice", switched: false, choice_index: 0 },
    });
  });

  it("desfazer reapresenta a MC sem resposta, mesmo com o mesmo card_id e version", async () => {
    serveSession(session(multipleChoiceCard()));
    captureReveal(ok({ correct_index: 0, suggested_rating: "good" }));
    captureGrade();
    server.use(
      http.post("/api/v1/reviews/{review_id}/undo", ({ response }) =>
        response(200).json(session(multipleChoiceCard())),
      ),
    );
    const { user } = await render();

    await user.click(screen.getByRole("button", { name: "desistir" }));
    await screen.findByText("to stop doing something");
    await user.keyboard("{Enter}");
    await user.click(await screen.findByRole("button", { name: "Desfazer" }));

    await screen.findByText("Qual é o significado?");
    for (const option of ["desistir", "render-se", "levantar", "esperar"]) {
      const button = screen.getByRole("button", { name: option });
      expect(button).toBeEnabled();
      expect(button).not.toHaveAttribute("data-result");
    }
    expect(screen.queryByText("to stop doing something")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Good/ })).not.toBeInTheDocument();
  });

  it("as teclas 1 a 4 seguem valendo depois da resposta", async () => {
    serveSession(session(multipleChoiceCard()));
    captureReveal(ok({ correct_index: 0, suggested_rating: "good" }));
    const grades = captureGrade();
    const { user } = await render();

    await user.click(screen.getByRole("button", { name: "desistir" }));
    await screen.findByText("to stop doing something");
    await user.keyboard("4");

    await vi.waitFor(() => {
      expect(grades[0]?.rating).toBe("easy");
    });
  });

  it("espaço não revela e Enter sem resposta não faz nada", async () => {
    serveSession(session(multipleChoiceCard()));
    const reveals = captureReveal(ok({}));
    const { user } = await render();

    await user.keyboard(" ");
    await user.keyboard("{Enter}");

    expect(reveals).toHaveLength(0);
    expect(screen.queryByText("to stop doing something")).not.toBeInTheDocument();
  });

  it("trocar mostra o reconhecimento e a nota envia switched", async () => {
    serveSession(session(multipleChoiceCard()));
    const reveals = captureReveal(ok({}));
    const grades = captureGrade();
    const { user } = await render();

    await user.click(screen.getByRole("button", { name: "Trocar para reconhecimento" }));
    await user.click(await screen.findByRole("button", { name: /Toque para ver o verso/ }));
    await user.keyboard("{Enter}");
    expect(grades).toHaveLength(0);
    await user.keyboard("3");

    expect(reveals[0]).toEqual({ kind: "switch", version: 3 });
    await vi.waitFor(() => {
      expect(grades).toHaveLength(1);
    });
    expect(grades[0]?.exercise).toMatchObject({ presented: "multiple_choice", switched: true });
    expect(grades[0]?.exercise?.choice_index).toBeUndefined();
  });

  it.each([
    ["exercise_stale", "O cartão mudou. Carregando de novo."],
    ["card_stale", "Este cartão já foi revisado em outra tela. Atualizando…"],
    ["card_not_found", "Este termo foi excluído."],
  ])("%s avisa e recarrega a sessão", async (code, message) => {
    const calls = serveSession(session(multipleChoiceCard()), session(reviewCard()));
    captureReveal(() => HttpResponse.json({ detail: { code } }, { status: 409 }));
    const { user } = await render();

    await user.click(screen.getByRole("button", { name: "desistir" }));

    expect(await screen.findByText(message)).toBeInTheDocument();
    await vi.waitFor(() => {
      expect(calls()).toBe(2);
    });
  });

  it("erro de rede no reveal mostra a mensagem e permite tentar de novo", async () => {
    serveSession(session(multipleChoiceCard()));
    let fail = true;
    captureReveal(() => {
      if (fail) return HttpResponse.error();
      return HttpResponse.json(revealResponse({ correct_index: 0, suggested_rating: "good" }));
    });
    const { user } = await render();

    await user.click(screen.getByRole("button", { name: "desistir" }));
    expect(
      await screen.findByText("Não foi possível conferir a resposta. Tente de novo."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "desistir" })).toBeEnabled();

    fail = false;
    await user.click(screen.getByRole("button", { name: "desistir" }));
    expect(await screen.findByText("to stop doing something")).toBeInTheDocument();
  });

  it.each([
    ["tempo limite", () => new Promise<never>(() => undefined)],
    ["502", () => Promise.resolve(HttpResponse.json({}, { status: 502 }))],
  ])("reveal repete uma vez depois de %s", async (_, firstReply) => {
    serveSession(session(multipleChoiceCard()));
    let attempts = 0;
    server.use(
      http.post("/api/v1/cards/{card_id}/exercise/reveal", async ({ response }) => {
        attempts += 1;
        if (attempts === 1) return response.untyped(await firstReply());
        return response.untyped(
          HttpResponse.json(revealResponse({ correct_index: 0, suggested_rating: "good" })),
        );
      }),
    );
    const { user } = await render();
    shortenTimeouts();

    await user.click(screen.getByRole("button", { name: "desistir" }));

    expect(await screen.findByText("to stop doing something")).toBeInTheDocument();
    expect(attempts).toBe(2);
  });

  it("reveal não repete depois de um 4xx", async () => {
    serveSession(session(multipleChoiceCard()));
    const reveals = captureReveal(() => HttpResponse.json({}, { status: 422 }));
    const { user } = await render();

    await user.click(screen.getByRole("button", { name: "desistir" }));

    expect(
      await screen.findByText("Não foi possível conferir a resposta. Tente de novo."),
    ).toBeInTheDocument();
    expect(reveals).toHaveLength(1);
  });
});

describe("escuta", () => {
  const AUDIO = { status: "ready", clip_id: "front" } as const;

  function serveSettings(autoplay_sentence: boolean) {
    server.use(
      http.get("/api/v1/settings", ({ response }) =>
        response(200).json({ ...defaultSettings(), autoplay_term: true, autoplay_sentence }),
      ),
    );
  }

  it("a frente tem só o áudio: sem termo, texto da frase nem verso", async () => {
    serveSession(session(listeningCard(NO_AUDIO)));
    await render("Ouça a frase");

    expect(screen.getByRole("button", { name: "Mostrar resposta" })).toBeInTheDocument();
    expect(screen.queryByText("give up")).not.toBeInTheDocument();
    expect(screen.queryByText(/She gave up/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Good/ })).not.toBeInTheDocument();
  });

  it.each([
    [
      "clique em Mostrar resposta",
      async (user: ReturnType<typeof userEvent.setup>) => {
        await user.click(screen.getByRole("button", { name: "Mostrar resposta" }));
      },
    ],
    [
      "espaço",
      async (user: ReturnType<typeof userEvent.setup>) => {
        await user.keyboard(" ");
      },
    ],
  ])("%s chama o reveal e mostra termo, frase e verso, sem sugerida", async (_name, act) => {
    serveSession(session(listeningCard(NO_AUDIO)));
    const reveals = captureReveal(ok({}));
    const { user } = await render("Ouça a frase");

    await act(user);

    expect(await screen.findByText("to stop doing something")).toBeInTheDocument();
    expect(reveals[0]).toEqual({ kind: "listening", version: 3 });
    expect(screen.getByText("give up")).toBeInTheDocument();
    expect(screen.getByText("gave up", { selector: "mark" })).toBeInTheDocument();
    expect(screen.queryByText(/sugerida/)).not.toBeInTheDocument();
  });

  it("Enter sem sugerida não faz nada", async () => {
    serveSession(session(listeningCard(NO_AUDIO)));
    captureReveal(ok({}));
    const grades = captureGrade();
    const { user } = await render("Ouça a frase");

    await user.keyboard(" ");
    await screen.findByText("to stop doing something");
    await user.keyboard("{Enter}");

    expect(grades).toHaveLength(0);
  });

  it("autoplay_sentence ligado toca só a frase, não o termo", async () => {
    serveSettings(true);
    serveSession(session(listeningCard(AUDIO)));
    const playSpy = vi.spyOn(audioPlayer, "play").mockResolvedValue();
    await render("Ouça a frase");

    await vi.waitFor(() => {
      expect(playSpy).toHaveBeenCalledWith("/api/v1/audio/front", expect.anything());
    });
    expect(playSpy).toHaveBeenCalledOnce();
  });

  it("autoplay_sentence desligado não toca", async () => {
    serveSettings(false);
    serveSession(session(listeningCard(AUDIO)));
    const playSpy = vi.spyOn(audioPlayer, "play").mockResolvedValue();
    await render("Ouça a frase");
    await new Promise((resolve) => setTimeout(resolve, 50));

    expect(playSpy).not.toHaveBeenCalled();
  });

  it("trocar leva ao reconhecimento e a nota envia switched", async () => {
    serveSession(session(listeningCard(NO_AUDIO)));
    const reveals = captureReveal(ok({}));
    const grades = captureGrade();
    const { user } = await render("Ouça a frase");

    await user.click(screen.getByRole("button", { name: "Trocar para reconhecimento" }));
    await user.click(await screen.findByRole("button", { name: /Toque para ver o verso/ }));
    await user.keyboard("3");

    expect(reveals[0]).toEqual({ kind: "switch", version: 3 });
    await vi.waitFor(() => {
      expect(grades[0]?.exercise).toMatchObject({ presented: "listening", switched: true });
    });
  });
});

describe("reconhecimento", () => {
  it("continua como antes: espaço revela, sem sugerida, nota sem exercício", async () => {
    serveSession(session(reviewCard()));
    const grades = captureGrade();
    const { user } = await render();

    await user.keyboard(" ");
    await screen.findByText("to stop doing something");
    expect(screen.queryByText(/sugerida/)).not.toBeInTheDocument();
    await user.keyboard("3");

    await vi.waitFor(() => {
      expect(grades).toHaveLength(1);
    });
    expect(grades[0]?.exercise).toBeUndefined();
    expect(CARD_ID).toBe(recognitionCard().card_id);
  });
});

describe("efeitos sonoros", () => {
  function serveSettings(sound_effects: boolean) {
    let served = false;
    server.use(
      http.get("/api/v1/settings", ({ response }) => {
        served = true;
        return response(200).json({ ...defaultSettings(), sound_effects });
      }),
    );
    return async () => {
      await vi.waitFor(() => {
        expect(served).toBe(true);
      });
      await new Promise((resolve) => setTimeout(resolve, 50));
    };
  }

  it.each([
    [0, "correct1"],
    [1, "wrong"],
  ])(
    "escolher a opção com a certa em %i toca %s; a nota não toca",
    async (correct_index, sound) => {
      const settled = serveSettings(true);
      const play = vi.spyOn(soundEffects, "play").mockImplementation(() => undefined);
      serveSession(session(multipleChoiceCard()));
      captureReveal(ok({ correct_index, suggested_rating: "good" }));
      server.use(
        http.post("/api/v1/cards/{card_id}/reviews", ({ response }) =>
          response.untyped(
            HttpResponse.json({
              review_id: REVIEW_ID,
              session: session(reviewCard({ version: 9 })),
            }),
          ),
        ),
      );
      const { user } = await render();
      await settled();

      await user.click(screen.getByRole("button", { name: "desistir" }));
      await screen.findByText("to stop doing something");
      expect(play.mock.calls).toEqual([[sound]]);

      await user.keyboard("3");
      await screen.findByRole("button", { name: /Toque para ver o verso/ });
      expect(play).toHaveBeenCalledOnce();
    },
  );

  it("reconhecimento: silêncio ao revelar, toque ao dar a nota", async () => {
    const settled = serveSettings(true);
    const play = vi.spyOn(soundEffects, "play").mockImplementation(() => undefined);
    serveSession(session(reviewCard()));
    server.use(
      http.post("/api/v1/cards/{card_id}/reviews", ({ response }) =>
        response.untyped(
          HttpResponse.json({ review_id: REVIEW_ID, session: session(reviewCard({ version: 9 })) }),
        ),
      ),
    );
    const { user } = await render();
    await settled();

    await user.keyboard(" ");
    expect(play).not.toHaveBeenCalled();
    await user.keyboard("1");
    await screen.findByRole("button", { name: /Toque para ver o verso/ });
    expect(play.mock.calls).toEqual([["graded"]]);
  });

  it("escuta não tem som ao mostrar a resposta", async () => {
    const settled = serveSettings(true);
    const play = vi.spyOn(soundEffects, "play").mockImplementation(() => undefined);
    serveSession(session(listeningCard(NO_AUDIO)));
    captureReveal(ok({}));
    const { user } = await render("Ouça a frase");
    await settled();

    await user.keyboard(" ");
    await screen.findByText("to stop doing something");
    expect(play).not.toHaveBeenCalled();
  });

  it("desligado nas configurações não toca", async () => {
    const settled = serveSettings(false);
    const play = vi.spyOn(soundEffects, "play").mockImplementation(() => undefined);
    serveSession(session(multipleChoiceCard()));
    captureReveal(ok({ correct_index: 0 }));
    const { user } = await render();
    await settled();

    await user.click(screen.getByRole("button", { name: "desistir" }));
    await screen.findByText("to stop doing something");
    expect(play).not.toHaveBeenCalled();
  });
});
