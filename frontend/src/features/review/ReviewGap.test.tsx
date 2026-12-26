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
import { GAP_ID, gapCard, revealResponse, session } from "./test-data";

type GradeBody = components["schemas"]["GradeRequest"];
type Reveal = components["schemas"]["ExerciseRevealResponse"];

function setup(card = gapCard(2), reveal: Partial<Reveal> = {}) {
  const reveals: unknown[] = [];
  const hints: unknown[] = [];
  const grades: GradeBody[] = [];
  server.use(
    http.get("/api/v1/review/session", ({ response }) => response(200).json(session(card))),
    http.post("/api/v1/cards/{card_id}/exercise/reveal", async ({ request, response }) => {
      reveals.push(await request.json());
      return response.untyped(HttpResponse.json(revealResponse(reveal)));
    }),
    http.post("/api/v1/cards/{card_id}/exercise/hint", async ({ request, response }) => {
      hints.push(await request.json());
      return response(200).json({ hints: ["g___", "u_"] });
    }),
    http.post("/api/v1/cards/{card_id}/reviews", async ({ request, response }) => {
      grades.push(await request.json());
      return response.untyped(
        HttpResponse.json({
          review_id: "55555555-5555-4555-8555-555555555555",
          session: session(null),
        }),
      );
    }),
  );
  return { reveals, hints, grades };
}

async function render() {
  await renderWithRouter(<ReviewSession extend={false} />, { path: "/review" });
  await screen.findByLabelText("Lacuna 1");
  return userEvent.setup();
}

afterEach(() => {
  cleanup();
});

describe("lacuna", () => {
  it("2 partes: 2 campos, foco no 1º, Enter passa ao 2º e no 2º envia", async () => {
    const { reveals } = setup(gapCard(2), {
      result: "correct",
      expected_parts: ["gave", "up"],
      suggested_rating: "good",
    });
    const user = await render();

    expect(screen.getByLabelText("Lacuna 1")).toHaveFocus();
    expect(screen.queryByRole("button", { name: /Good/ })).not.toBeInTheDocument();
    await user.keyboard("gave{Enter}");
    expect(screen.getByLabelText("Lacuna 2")).toHaveFocus();
    expect(reveals).toHaveLength(0);
    await user.keyboard("up{Enter}");

    await screen.findByText("Certo!");
    expect(reveals[0]).toEqual({
      kind: "gap",
      gap_sentence_id: GAP_ID,
      parts: ["gave", "up"],
      hint_used: false,
      version: 3,
    });
  });

  it("Enter durante a composição (IME) não avança", async () => {
    setup(gapCard(2));
    const user = await render();
    await user.click(screen.getByLabelText("Lacuna 1"));

    const field = screen.getByLabelText("Lacuna 1");
    const event = new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true });
    Object.defineProperty(event, "isComposing", { value: true });
    field.dispatchEvent(event);

    expect(field).toHaveFocus();
  });

  it("Dica mostra as máscaras e a nota envia hint_used", async () => {
    const { hints, reveals, grades } = setup(gapCard(2), {
      result: "wrong",
      expected_parts: ["gave", "up"],
      suggested_rating: "again",
    });
    const user = await render();

    await user.click(screen.getByRole("button", { name: "Dica" }));
    expect(await screen.findByText("g___")).toBeVisible();
    expect(screen.getByText("u_")).toBeVisible();
    expect(screen.getByLabelText("Lacuna 1")).toHaveAccessibleDescription(/g___.*4 letras/);
    expect(hints[0]).toEqual({ version: 3, gap_sentence_id: GAP_ID });
    expect(screen.getByRole("button", { name: "Dica" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Enviar" }));
    await screen.findByText(/A resposta era/);
    expect(reveals[0]).toMatchObject({ hint_used: true });
    await user.keyboard("1");
    await vi.waitFor(() => {
      expect(grades).toHaveLength(1);
    });
    expect(grades[0]?.exercise).toMatchObject({
      presented: "gap",
      switched: false,
      gap_sentence_id: GAP_ID,
      hint_used: true,
    });
  });

  function failHint(failures: number, fail: () => Response) {
    let calls = 0;
    server.use(
      http.post("/api/v1/cards/{card_id}/exercise/hint", ({ response }) => {
        calls += 1;
        if (calls <= failures) return response.untyped(fail());
        return response(200).json({ hints: ["g___", "u_"] });
      }),
    );
    return () => calls;
  }

  it.each([
    ["rede", () => HttpResponse.error()],
    ["servidor", () => new HttpResponse(null, { status: 502 })],
  ])("dica: falha passageira de %s é repetida sem mostrar erro", async (_, fail) => {
    setup(gapCard(2));
    const calls = failHint(1, fail);
    const user = await render();

    await user.click(screen.getByRole("button", { name: "Dica" }));

    expect(await screen.findByText("g___", undefined, { timeout: 3000 })).toBeVisible();
    expect(calls()).toBe(2);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("dica: falha que continua mostra a mensagem própria, mantém o texto e permite repetir", async () => {
    setup(gapCard(2));
    const calls = failHint(2, () => HttpResponse.error());
    const user = await render();

    await user.type(screen.getByLabelText("Lacuna 1"), "ga");
    await user.click(screen.getByRole("button", { name: "Dica" }));

    expect(await screen.findByRole("alert", undefined, { timeout: 3000 })).toHaveTextContent(
      "Não foi possível carregar a dica. Tente de novo.",
    );
    expect(calls()).toBe(2);
    expect(screen.getByLabelText("Lacuna 1")).toHaveValue("ga");

    await user.click(screen.getByRole("button", { name: "Dica" }));
    expect(await screen.findByText("g___")).toBeVisible();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("dica: resposta 4xx não é repetida", async () => {
    setup(gapCard(2));
    const calls = failHint(1, () => new HttpResponse(null, { status: 422 }));
    const user = await render();

    await user.click(screen.getByRole("button", { name: "Dica" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar a dica.");
    expect(calls()).toBe(1);
  });

  it("close_form mostra a forma esperada", async () => {
    setup(gapCard(1), {
      result: "close_form",
      expected_parts: ["gave up"],
      suggested_rating: "hard",
    });
    const user = await render();

    await user.type(screen.getByLabelText("Lacuna 1"), "give up{Enter}");

    expect(await screen.findByText("gave up", { selector: "em" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Certo! Na frase, a forma é gave up");
  });

  it("wrong mostra a resposta; Enter registra a sugerida com as partes", async () => {
    const { grades } = setup(gapCard(2), {
      result: "wrong",
      expected_parts: ["gave", "up"],
      suggested_rating: "again",
    });
    const user = await render();

    await user.type(screen.getByLabelText("Lacuna 1"), "x{Enter}y{Enter}");

    expect(await screen.findByRole("status")).toHaveTextContent("A resposta era gave … up");
    expect(screen.queryByLabelText("Lacuna 1")).not.toBeInTheDocument();
    await user.keyboard("{Enter}");
    await vi.waitFor(() => {
      expect(grades).toHaveLength(1);
    });
    expect(grades[0]).toMatchObject({
      rating: "again",
      exercise: { presented: "gap", parts: ["x", "y"], hint_used: false },
    });
  });

  it.each([
    ["correct", "correct1"],
    ["close_form", "correct1"],
    ["close_typo", "close"],
    ["wrong", "wrong"],
  ] as const)("resultado %s toca %s", async (result, sound) => {
    setup(gapCard(1), { result, expected_parts: ["gave up"], suggested_rating: "good" });
    const play = vi.spyOn(soundEffects, "play").mockImplementation(() => undefined);
    const user = await render();
    await new Promise((resolve) => setTimeout(resolve, 50));

    await user.type(screen.getByLabelText("Lacuna 1"), "gave up{Enter}");
    await screen.findByRole("status");

    expect(play.mock.calls).toEqual([[sound]]);
    play.mockRestore();
  });

  it("áudio só depois do envio, com autoplay_sentence ligado", async () => {
    server.use(
      http.get("/api/v1/settings", ({ response }) =>
        response(200).json({ ...defaultSettings(), autoplay_sentence: true }),
      ),
    );
    setup(gapCard(1), {
      result: "correct",
      expected_parts: ["gave up"],
      suggested_rating: "good",
      gap_audio: { status: "ready", clip_id: "gap" },
    });
    vi.spyOn(audioPlayer, "unlock").mockImplementation(() => undefined);
    const playSpy = vi.spyOn(audioPlayer, "play").mockResolvedValue();
    const user = await render();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(playSpy).not.toHaveBeenCalled();

    await user.type(screen.getByLabelText("Lacuna 1"), "gave up{Enter}");

    await vi.waitFor(() => {
      expect(playSpy).toHaveBeenCalledWith("/api/v1/audio/gap");
    });
  });

  it("trocar mostra o reconhecimento e a nota envia switched com a frase", async () => {
    const { reveals, grades } = setup(gapCard(2));
    const user = await render();

    await user.click(screen.getByRole("button", { name: "Trocar para reconhecimento" }));
    await user.click(await screen.findByRole("button", { name: /Toque para ver o verso/ }));
    await user.keyboard("3");

    expect(reveals[0]).toEqual({ kind: "switch", version: 3 });
    await vi.waitFor(() => {
      expect(grades).toHaveLength(1);
    });
    expect(grades[0]?.exercise).toMatchObject({
      presented: "gap",
      switched: true,
      gap_sentence_id: GAP_ID,
    });
    expect(grades[0]?.exercise?.parts).toBeUndefined();
  });

  it("dica continua visível com o campo já preenchido", async () => {
    setup(gapCard(2));
    const user = await render();

    await user.type(screen.getByLabelText("Lacuna 1"), "ga");
    await user.click(screen.getByRole("button", { name: "Dica" }));

    expect(await screen.findByText("g___")).toBeVisible();
    expect(screen.getByLabelText("Lacuna 1")).toHaveValue("ga");
  });

  it("result correct marca todas as partes como certas mesmo com espaço, aspas ou caixa diferentes", async () => {
    setup(gapCard(2), {
      result: "correct",
      expected_parts: ["don\u2019t", "give  up"],
      suggested_rating: "good",
    });
    const user = await render();

    await user.type(screen.getByLabelText("Lacuna 1"), "Don't{Enter}giveup{Enter}");

    await screen.findByText("Certo!");
    const marked = document.querySelectorAll("[data-result]");
    expect(marked).toHaveLength(2);
    marked.forEach((node) => {
      expect(node).toHaveAttribute("data-result", "correct");
    });
  });

  it("close_typo só marca como certa a parte equivalente pela normalização do servidor", async () => {
    setup(gapCard(2), {
      result: "close_typo",
      expected_parts: ["don\u2019t", "give up"],
      suggested_rating: "hard",
    });
    const user = await render();

    await user.type(screen.getByLabelText("Lacuna 1"), "Don't{Enter}giv up{Enter}");

    await screen.findByText(/Quase!/);
    const marked = document.querySelectorAll("[data-result]");
    expect(marked[0]).toHaveAttribute("data-result", "correct");
    expect(marked[1]).toHaveAttribute("data-result", "close");
  });

  it("desfazer reapresenta a mesma lacuna, com os campos limpos", async () => {
    setup(gapCard(2), {
      result: "correct",
      expected_parts: ["gave", "up"],
      suggested_rating: "good",
    });
    server.use(
      http.post("/api/v1/reviews/{review_id}/undo", ({ response }) =>
        response(200).json(session(gapCard(2))),
      ),
    );
    const user = await render();

    await user.type(screen.getByLabelText("Lacuna 1"), "gave{Enter}up{Enter}");
    await screen.findByText("Certo!");
    await user.keyboard("{Enter}");
    await user.click(await screen.findByRole("button", { name: "Desfazer" }));

    const first = await screen.findByLabelText("Lacuna 1");
    expect(first).toHaveValue("");
    expect(screen.getByLabelText("Lacuna 2")).toHaveValue("");
    expect(screen.queryByText("Certo!")).not.toBeInTheDocument();
  });

  it("coreano: campos com lang ko, sem romanização, Enter avança e espaço livre vale", async () => {
    server.use(
      http.get("/api/v1/languages", ({ response }) =>
        response(200).json({
          active: "ko",
          studying: [{ language: "ko", name: "Coreano", due_count: 0 }],
          available: [],
        }),
      ),
    );
    const { reveals } = setup(gapCard(2), {
      result: "correct",
      expected_parts: ["안 들어요", "먹어요"],
      suggested_rating: "good",
    });
    const user = await render();

    expect(screen.getByLabelText("Lacuna 1")).toHaveAttribute("lang", "ko");
    expect(screen.getByLabelText("Lacuna 2")).toHaveAttribute("lang", "ko");
    await user.type(screen.getByLabelText("Lacuna 1"), "안들어요{Enter}");
    expect(screen.getByLabelText("Lacuna 2")).toHaveFocus();
    await user.type(screen.getByLabelText("Lacuna 2"), "먹어요{Enter}");

    await screen.findByText("Certo!");
    expect(reveals).toHaveLength(1);
    document.querySelectorAll("[data-result]").forEach((node) => {
      expect(node).toHaveAttribute("data-result", "correct");
    });
    expect(screen.queryByText(/romaniz/i)).not.toBeInTheDocument();
  });
});
