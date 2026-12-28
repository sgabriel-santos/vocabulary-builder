import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import type { components } from "@/api/schema";
import { AUDIO_POLL_MAX_MS, POLL_INTERVAL_MS } from "@/features/enrichment/polling";
import { http } from "@/test/handlers";
import { installRecording, uninstallRecording } from "@/test/media-recorder";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { PracticeScreen } from "./PracticeScreen";
import { RECORDING_SAVE_FAILED_MESSAGE } from "./Recorder";
import {
  attempt,
  ATTEMPT_ID,
  drawnTerm,
  drawResult,
  readyAudio,
  roundDetail,
  ROUND_ID,
  submitResult,
  termId,
} from "./test-data";

type DrawBody = components["schemas"]["DrawRequest"];
type SubmitBody = components["schemas"]["SubmitRequest"];

const TEXT = "I gived up because I was grumpy";

/** Cada chamada ao sorteio devolve o próximo resultado da lista (o último se repete). */
function serveDraws(...results: ReturnType<typeof drawResult>[]) {
  const bodies: DrawBody[] = [];
  server.use(
    http.post("/api/v1/practice/draws", async ({ request, response }) => {
      bodies.push(await request.json());
      const result = results[Math.min(bodies.length - 1, results.length - 1)];
      return response(200).json(result ?? drawResult([]));
    }),
  );
  return bodies;
}

function serveSubmit(...results: (ReturnType<typeof submitResult> | Response)[]) {
  const bodies: SubmitBody[] = [];
  server.use(
    http.post("/api/v1/practice/attempts", async ({ request, response }) => {
      bodies.push(await request.json());
      const result = results[Math.min(bodies.length - 1, results.length - 1)];
      if (result instanceof Response) return response.untyped(result);
      return response(201).json(result ?? submitResult());
    }),
  );
  return bodies;
}

function apiErrorResponse(status: number, detail: Record<string, unknown>) {
  return HttpResponse.json({ detail }, { status });
}

const THREE = drawResult([drawnTerm(1), drawnTerm(2), drawnTerm(3)], 10);

async function renderScreen() {
  const view = await renderWithRouter(<PracticeScreen />, { path: "/practice" });
  return { ...view, user: userEvent.setup() };
}

async function typeAndSubmit(user: ReturnType<typeof userEvent.setup>, text = TEXT) {
  const field = screen.getByLabelText("Sua frase");
  await user.clear(field);
  await user.type(field, text);
  await user.click(screen.getByRole("button", { name: "Enviar" }));
}

describe("PracticeScreen", () => {
  afterEach(() => {
    window.localStorage.clear();
  });

  describe("sorteio", () => {
    it("sorteia 3 termos por padrão ao abrir e tem o link do histórico", async () => {
      const draws = serveDraws(THREE);
      await renderScreen();

      expect(await screen.findByText("term 1")).toBeInTheDocument();
      expect(screen.getByText("term 3")).toBeInTheDocument();
      expect(draws).toEqual([{ count: 3, exclude_term_ids: [] }]);
      expect(screen.getByRole("button", { name: "3" })).toHaveAttribute("aria-pressed", "true");
      expect(screen.getByRole("link", { name: "Histórico" })).toHaveAttribute(
        "href",
        "/practice/history",
      );
    });

    it("usa a quantidade lembrada no aparelho", async () => {
      window.localStorage.setItem("vocab.practice.termCount", "4");
      const draws = serveDraws(THREE);
      await renderScreen();

      await screen.findByText("term 1");
      expect(draws[0]?.count).toBe(4);
      expect(screen.getByRole("button", { name: "4" })).toHaveAttribute("aria-pressed", "true");
    });

    it("mudar a quantidade grava a escolha e sorteia de novo", async () => {
      const draws = serveDraws(THREE, drawResult([drawnTerm(4), drawnTerm(5)], 10));
      const { user } = await renderScreen();
      await screen.findByText("term 1");

      await user.click(screen.getByRole("button", { name: "2" }));

      expect(await screen.findByText("term 4")).toBeInTheDocument();
      expect(screen.queryByText("term 1")).not.toBeInTheDocument();
      expect(draws[1]).toEqual({ count: 2, exclude_term_ids: [] });
      expect(window.localStorage.getItem("vocab.practice.termCount")).toBe("2");
    });

    it("'Trocar' pede 1 termo fora dos atuais e substitui só aquele", async () => {
      const draws = serveDraws(THREE, drawResult([drawnTerm(7)], 10));
      const { user } = await renderScreen();
      await screen.findByText("term 1");

      await user.click(screen.getByRole("button", { name: "Trocar: term 2" }));

      expect(await screen.findByText("term 7")).toBeInTheDocument();
      expect(draws[1]).toEqual({
        count: 1,
        exclude_term_ids: [termId(1), termId(2), termId(3)],
      });
      const names = screen
        .getAllByRole("button", { name: /^Trocar: / })
        .map((button) => button.getAttribute("aria-label"));
      expect(names).toEqual(["Trocar: term 1", "Trocar: term 7", "Trocar: term 3"]);
    });

    it("'Trocar' fica desativado sem outro termo elegível", async () => {
      serveDraws(drawResult([drawnTerm(1), drawnTerm(2), drawnTerm(3)], 3));
      await renderScreen();
      await screen.findByText("term 1");

      expect(screen.getByRole("button", { name: "Trocar: term 1" })).toBeDisabled();
    });

    it("'Sortear outros' troca todos os termos", async () => {
      const draws = serveDraws(THREE, drawResult([drawnTerm(4), drawnTerm(5), drawnTerm(6)], 10));
      const { user } = await renderScreen();
      await screen.findByText("term 1");

      await user.click(screen.getByRole("button", { name: "Sortear outros" }));

      expect(await screen.findByText("term 6")).toBeInTheDocument();
      expect(screen.queryByText("term 1")).not.toBeInTheDocument();
      expect(draws[1]).toEqual({ count: 3, exclude_term_ids: [] });
    });

    it("'Ver significados' mostra os sentidos do termo", async () => {
      serveDraws(drawResult([drawnTerm(1), drawnTerm(2, { senses: [] })], 10));
      const { user } = await renderScreen();
      await screen.findByText("term 1");

      await user.click(screen.getByRole("button", { name: "Ver significados: term 1" }));
      await user.click(screen.getByRole("button", { name: "Ver significados: term 2" }));

      expect(screen.getByText(/definition 1 — tradução 1/)).toBeInTheDocument();
      expect(screen.getByText("Este termo ainda não tem significados")).toBeInTheDocument();
    });

    it("sem termos elegíveis mostra a mensagem com o link para a revisão", async () => {
      await renderScreen();

      expect(
        await screen.findByText(
          "A prática usa termos que você já começou a revisar. Depois da primeira revisão, eles aparecem aqui.",
        ),
      ).toBeInTheDocument();
      // As frases já salvas continuam acessíveis sem termos para sortear.
      expect(screen.getByRole("link", { name: "Histórico" })).toHaveAttribute(
        "href",
        "/practice/history",
      );
      expect(screen.getByRole("link", { name: "Ir para a revisão" })).toHaveAttribute(
        "href",
        "/review",
      );
      expect(screen.queryByLabelText("Sua frase")).not.toBeInTheDocument();
    });

    it("avisa quando há só 1 termo elegível", async () => {
      serveDraws(drawResult([drawnTerm(1)], 1));
      await renderScreen();

      expect(
        await screen.findByText("Só há 1 termo disponível para a prática"),
      ).toBeInTheDocument();
    });

    it("avisa quando há menos termos que o pedido (plural)", async () => {
      serveDraws(drawResult([drawnTerm(1), drawnTerm(2)], 2));
      await renderScreen();

      expect(
        await screen.findByText("Só há 2 termos disponíveis para a prática"),
      ).toBeInTheDocument();
    });

    it("falha no sorteio oferece tentar de novo", async () => {
      let calls = 0;
      server.use(
        http.post("/api/v1/practice/draws", ({ response }) => {
          calls += 1;
          if (calls === 1) return response.untyped(new Response(null, { status: 500 }));
          return response(200).json(THREE);
        }),
      );
      const { user } = await renderScreen();

      await user.click(await screen.findByRole("button", { name: "Tentar de novo" }));

      expect(await screen.findByText("term 1")).toBeInTheDocument();
    });
  });

  describe("envio e avaliação", () => {
    it("1º envio manda os termos (sem rodada) e mostra a avaliação", async () => {
      serveDraws(THREE);
      const submits = serveSubmit(submitResult());
      const { user } = await renderScreen();
      await screen.findByText("term 1");

      await typeAndSubmit(user);

      expect(await screen.findByRole("heading", { name: "Por termo" })).toBeInTheDocument();
      expect(submits).toEqual([{ term_ids: [termId(1), termId(2), termId(3)], text: TEXT }]);
      expect(screen.getByText("I gave up because I was grumpy.")).toBeInTheDocument();
      expect(screen.getByRole("region", { name: "Resumo" })).toHaveTextContent(
        "compreensível, mas estranho",
      );
      expect(screen.getByText(TEXT)).toBeInTheDocument();
      // Termos fixos depois do envio (RN-008); o texto fica para editar e reenviar.
      await user.click(screen.getByRole("button", { name: "Voltar" }));
      expect(screen.queryByRole("button", { name: /^Trocar/ })).not.toBeInTheDocument();
      expect(screen.getByLabelText("Sua frase")).toHaveValue(TEXT);
    });

    it("mostra 'Avaliando sua frase…' enquanto espera a avaliação", async () => {
      serveDraws(THREE);
      let release: () => void = () => undefined;
      server.use(
        http.post("/api/v1/practice/attempts", async ({ response }) => {
          await new Promise<void>((resolve) => {
            release = resolve;
          });
          return response(201).json(submitResult());
        }),
      );
      const { user } = await renderScreen();
      await screen.findByText("term 1");

      await typeAndSubmit(user);

      expect(await screen.findByText("Avaliando sua frase…")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Sortear outros" })).toBeDisabled();
      expect(screen.getByRole("button", { name: "2" })).toBeDisabled();
      release();
      expect(await screen.findByRole("heading", { name: "Por termo" })).toBeInTheDocument();
      expect(screen.queryByText("Avaliando sua frase…")).not.toBeInTheDocument();
    });

    it("reenvio usa a rodada salva e mostra a tentativa nova", async () => {
      serveDraws(THREE);
      const second = attempt({
        id: "66666666-6666-4666-8666-666666666666",
        evaluation: { ...attempt().evaluation, suggested_text: "I gave up, grumpy as I was." },
      });
      const submits = serveSubmit(submitResult(), { round_id: ROUND_ID, attempt: second });
      const { user } = await renderScreen();
      await screen.findByText("term 1");
      await typeAndSubmit(user);
      await screen.findByRole("heading", { name: "Por termo" });
      await user.click(screen.getByRole("button", { name: "Voltar" }));

      await typeAndSubmit(user, "I gave up because I was grumpy");

      expect(await screen.findByText("I gave up, grumpy as I was.")).toBeInTheDocument();
      expect(submits[1]).toEqual({ round_id: ROUND_ID, text: "I gave up because I was grumpy" });
      await user.click(screen.getByRole("button", { name: "Voltar" }));
      expect(screen.queryByRole("button", { name: /^Trocar/ })).not.toBeInTheDocument();
    });

    it("termo indisponível no envio fica marcado e o texto é mantido", async () => {
      serveDraws(THREE);
      serveSubmit(
        apiErrorResponse(409, { code: "practice_terms_unavailable", term_ids: [termId(2)] }),
      );
      const { user } = await renderScreen();
      await screen.findByText("term 1");

      await typeAndSubmit(user);

      expect(
        await screen.findByText(/não está mais disponível\. Troque-o para continuar\./),
      ).toHaveTextContent("O termo term 2 não está mais disponível. Troque-o para continuar.");
      expect(screen.getByLabelText("Sua frase")).toHaveValue(TEXT);
      expect(screen.getByRole("button", { name: "Trocar: term 2" })).toBeEnabled();
      expect(screen.queryByRole("heading", { name: "Por termo" })).not.toBeInTheDocument();
    });

    it("trocar o termo indisponível tira a marcação", async () => {
      serveDraws(THREE, drawResult([drawnTerm(8)], 10));
      serveSubmit(
        apiErrorResponse(409, { code: "practice_terms_unavailable", term_ids: [termId(2)] }),
      );
      const { user } = await renderScreen();
      await screen.findByText("term 1");
      await typeAndSubmit(user);
      await screen.findByText(/não está mais disponível/);

      await user.click(screen.getByRole("button", { name: "Trocar: term 2" }));

      expect(await screen.findByText("term 8")).toBeInTheDocument();
      expect(screen.queryByText(/não está mais disponível/)).not.toBeInTheDocument();
    });

    it("IA em pausa mostra a mensagem, sem tentar de novo", async () => {
      serveDraws(THREE);
      serveSubmit(apiErrorResponse(409, { code: "ai_paused" }));
      const { user } = await renderScreen();
      await screen.findByText("term 1");

      await typeAndSubmit(user);

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "A IA está em pausa por enquanto.",
      );
      expect(screen.queryByRole("button", { name: "Tentar de novo" })).not.toBeInTheDocument();
    });

    it("limite diário atingido mostra a mensagem e mantém o texto", async () => {
      serveDraws(THREE);
      serveSubmit(
        apiErrorResponse(409, { code: "daily_limit_reached", spent: "0.50", limit: "0.50" }),
      );
      const { user } = await renderScreen();
      await screen.findByText("term 1");

      await typeAndSubmit(user);

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "Limite diário de IA atingido. A prática volta amanhã.",
      );
      expect(screen.getByLabelText("Sua frase")).toHaveValue(TEXT);
      // Tentar de novo não adianta até amanhã.
      expect(screen.queryByRole("button", { name: "Tentar de novo" })).not.toBeInTheDocument();
    });

    it("IA indisponível (503) mostra a falha, mantém o texto e permite tentar de novo", async () => {
      serveDraws(THREE);
      const submits = serveSubmit(
        apiErrorResponse(503, { code: "evaluation_unavailable" }),
        submitResult(),
      );
      const { user } = await renderScreen();
      await screen.findByText("term 1");

      await typeAndSubmit(user);

      expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível avaliar agora");
      expect(screen.getByLabelText("Sua frase")).toHaveValue(TEXT);

      await user.click(screen.getByRole("button", { name: "Tentar de novo" }));

      expect(await screen.findByRole("heading", { name: "Por termo" })).toBeInTheDocument();
      expect(submits[1]).toEqual({ term_ids: [termId(1), termId(2), termId(3)], text: TEXT });
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    });

    it("erro de rede mostra a falha e mantém o texto", async () => {
      serveDraws(THREE);
      server.use(
        http.post("/api/v1/practice/attempts", ({ response }) =>
          response.untyped(HttpResponse.error()),
        ),
      );
      const { user } = await renderScreen();
      await screen.findByText("term 1");

      await typeAndSubmit(user);

      expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível avaliar agora");
      expect(screen.getByLabelText("Sua frase")).toHaveValue(TEXT);
      expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeEnabled();
    });

    it("falha num reenvio mantém a avaliação anterior", async () => {
      serveDraws(THREE);
      serveSubmit(submitResult(), apiErrorResponse(503, { code: "evaluation_unavailable" }));
      const { user } = await renderScreen();
      await screen.findByText("term 1");
      await typeAndSubmit(user);
      await screen.findByRole("heading", { name: "Por termo" });

      await user.click(screen.getByRole("button", { name: "Voltar" }));

      await typeAndSubmit(user, "Another try");

      expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível avaliar agora");
      expect(screen.getByLabelText("Sua frase")).toHaveValue("Another try");
      await user.click(screen.getByRole("button", { name: "Ver avaliação" }));
      expect(screen.getByText("I gave up because I was grumpy.")).toBeInTheDocument();
    });

    it("'Praticar de novo' começa rodada nova e limpa texto e avaliação", async () => {
      const draws = serveDraws(THREE, drawResult([drawnTerm(4), drawnTerm(5), drawnTerm(6)], 10));
      const submits = serveSubmit(submitResult());
      const { user } = await renderScreen();
      await screen.findByText("term 1");
      await typeAndSubmit(user);
      await screen.findByRole("heading", { name: "Por termo" });

      await user.click(screen.getByRole("button", { name: "Praticar de novo" }));

      expect(await screen.findByText("term 4")).toBeInTheDocument();
      expect(draws).toHaveLength(2);
      expect(screen.queryByRole("heading", { name: "Por termo" })).not.toBeInTheDocument();
      expect(screen.getByLabelText("Sua frase")).toHaveValue("");
      expect(screen.getByRole("button", { name: "Trocar: term 4" })).toBeInTheDocument();

      await typeAndSubmit(user, "New round");
      await screen.findByRole("heading", { name: "Por termo" });
      expect(submits[1]).toEqual({
        term_ids: [termId(4), termId(5), termId(6)],
        text: "New round",
      });
    });

    it("mudar a quantidade depois do envio só grava a escolha", async () => {
      const draws = serveDraws(THREE);
      serveSubmit(submitResult());
      const { user } = await renderScreen();
      await screen.findByText("term 1");
      await typeAndSubmit(user);
      await screen.findByRole("heading", { name: "Por termo" });

      await user.click(screen.getByRole("button", { name: "Voltar" }));
      await user.click(screen.getByRole("button", { name: "4" }));

      expect(window.localStorage.getItem("vocab.practice.termCount")).toBe("4");
      expect(draws).toHaveLength(1);
      await user.click(screen.getByRole("button", { name: "Ver avaliação" }));
      expect(screen.getByRole("heading", { name: "Por termo" })).toBeInTheDocument();
    });
  });

  describe("gravação", () => {
    afterEach(() => {
      uninstallRecording();
    });

    it("a tentativa exibida tem 'Gravar'; a gravação vai para ela e a próxima começa sem", async () => {
      installRecording();
      serveDraws(THREE);
      const second = attempt({ id: "66666666-6666-4666-8666-666666666666" });
      serveSubmit(submitResult(), { round_id: ROUND_ID, attempt: second });
      const uploaded: string[] = [];
      server.use(
        http.put("/api/v1/practice/attempts/{attempt_id}/recording", ({ params, response }) => {
          uploaded.push(params.attempt_id);
          return response(200).json({
            recording_id: "77777777-7777-4777-8777-777777777777",
            mime_type: "audio/webm",
            recorded_at: "2026-12-09T12:01:00Z",
          });
        }),
      );
      const { user } = await renderScreen();
      await screen.findByText("term 1");
      await typeAndSubmit(user);

      const group = await screen.findByRole("group", { name: "Sua gravação" });
      await user.click(within(group).getByRole("button", { name: "Gravar e comparar" }));
      await user.click(await within(group).findByRole("button", { name: "Parar" }));
      expect(await within(group).findByRole("button", { name: "Regravar" })).toBeInTheDocument();
      expect(uploaded).toEqual([ATTEMPT_ID]);

      // A gravação continua lá depois de voltar ao texto e reabrir a avaliação.
      await user.click(screen.getByRole("button", { name: "Voltar" }));
      await user.click(screen.getByRole("button", { name: "Ver avaliação" }));
      expect(screen.getByRole("button", { name: "Regravar" })).toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: "Voltar" }));

      await typeAndSubmit(user, "I gave up because I was grumpy");

      await waitFor(() => {
        expect(
          within(screen.getByRole("group", { name: "Sua gravação" })).getByRole("button", {
            name: "Gravar e comparar",
          }),
        ).toBeInTheDocument();
      });
      expect(screen.queryByRole("button", { name: "Ouvir gravação" })).not.toBeInTheDocument();
    });

    /** Envio que só termina quando o teste chama `finish`. */
    function servePendingUpload() {
      let release: (status: number) => void = () => undefined;
      server.use(
        http.put("/api/v1/practice/attempts/{attempt_id}/recording", async ({ response }) => {
          const status = await new Promise<number>((resolve) => {
            release = resolve;
          });
          if (status !== 200) return response.untyped(new Response(null, { status }));
          return response(200).json({
            recording_id: "77777777-7777-4777-8777-777777777777",
            mime_type: "audio/webm",
            recorded_at: "2026-12-09T12:01:00Z",
          });
        }),
      );
      return (status = 200) => {
        release(status);
      };
    }

    async function recordAndLeave() {
      installRecording();
      serveDraws(THREE);
      serveSubmit(submitResult());
      const { user } = await renderScreen();
      await screen.findByText("term 1");
      await typeAndSubmit(user);
      const group = await screen.findByRole("group", { name: "Sua gravação" });
      await user.click(within(group).getByRole("button", { name: "Gravar e comparar" }));
      await user.click(await within(group).findByRole("button", { name: "Parar" }));
      expect(within(group).getByText("Salvando gravação…")).toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: "Voltar" }));
      return user;
    }

    it("voltar durante o envio não perde a gravação", async () => {
      const finish = servePendingUpload();
      const user = await recordAndLeave();

      await user.click(screen.getByRole("button", { name: "Ver avaliação" }));
      finish();

      expect(await screen.findByRole("button", { name: "Regravar" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Ouvir gravação" })).toBeInTheDocument();
    });

    it("falha do envio depois de voltar é avisada", async () => {
      const finish = servePendingUpload();
      await recordAndLeave();

      finish(500);

      expect(await screen.findByText(RECORDING_SAVE_FAILED_MESSAGE)).toBeInTheDocument();
    });

    it("antes do envio não há gravador", async () => {
      serveDraws(THREE);
      await renderScreen();
      await screen.findByText("term 1");

      expect(screen.queryByRole("group", { name: "Sua gravação" })).not.toBeInTheDocument();
    });
  });

  describe("áudio da versão sugerida", () => {
    beforeEach(() => {
      vi.useFakeTimers({ shouldAdvanceTime: true });
    });
    afterEach(() => {
      vi.useRealTimers();
    });

    const AUDIO_NAME = "Ouvir: I gave up because I was grumpy.";

    it("pronto na resposta: não consulta a rodada", async () => {
      serveDraws(THREE);
      serveSubmit(submitResult());
      let detailCalls = 0;
      server.use(
        http.get("/api/v1/practice/rounds/{round_id}", ({ response }) => {
          detailCalls += 1;
          return response(200).json(roundDetail([attempt()]));
        }),
      );
      const { user } = await renderScreen();
      await screen.findByText("term 1");
      await typeAndSubmit(user);

      expect(await screen.findByRole("button", { name: AUDIO_NAME })).not.toHaveAttribute(
        "aria-disabled",
      );
      await act(() => vi.advanceTimersByTimeAsync(3 * POLL_INTERVAL_MS));
      expect(detailCalls).toBe(0);
    });

    it("'gerando' consulta o detalhe da rodada até ficar pronto", async () => {
      serveDraws(THREE);
      serveSubmit(submitResult({ suggested_audio: { status: "generating", clip_id: null } }));
      let detailCalls = 0;
      server.use(
        http.get("/api/v1/practice/rounds/{round_id}", ({ params, response }) => {
          detailCalls += 1;
          const audio =
            detailCalls < 2 ? { status: "generating" as const, clip_id: null } : readyAudio();
          return response(200).json(
            roundDetail([attempt({ suggested_audio: audio })], params.round_id),
          );
        }),
      );
      const { user } = await renderScreen();
      await screen.findByText("term 1");
      await typeAndSubmit(user);

      expect(await screen.findByRole("button", { name: AUDIO_NAME })).toHaveAttribute(
        "aria-disabled",
        "true",
      );
      await act(() => vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS));
      await vi.waitFor(() => {
        expect(screen.getByRole("button", { name: AUDIO_NAME })).not.toHaveAttribute(
          "aria-disabled",
        );
      });

      await act(() => vi.advanceTimersByTimeAsync(3 * POLL_INTERVAL_MS));
      expect(detailCalls).toBe(2);
    });

    it("para de consultar depois de 2 min em 'gerando'", async () => {
      serveDraws(THREE);
      serveSubmit(submitResult({ suggested_audio: { status: "generating", clip_id: null } }));
      let detailCalls = 0;
      server.use(
        http.get("/api/v1/practice/rounds/{round_id}", ({ response }) => {
          detailCalls += 1;
          return response(200).json(
            roundDetail([attempt({ suggested_audio: { status: "generating", clip_id: null } })]),
          );
        }),
      );
      const { user } = await renderScreen();
      await screen.findByText("term 1");
      await typeAndSubmit(user);
      await screen.findByRole("button", { name: AUDIO_NAME });

      await act(() => vi.advanceTimersByTimeAsync(AUDIO_POLL_MAX_MS + POLL_INTERVAL_MS));
      const stopped = detailCalls;
      await act(() => vi.advanceTimersByTimeAsync(10 * POLL_INTERVAL_MS));

      expect(stopped).toBeGreaterThan(30);
      expect(detailCalls).toBe(stopped);
    });

    it("'Gerar áudio de novo' chama o retry e volta a consultar até ficar pronto", async () => {
      serveDraws(THREE);
      const failed = { status: "failed" as const, clip_id: readyAudio().clip_id };
      serveSubmit(submitResult({ suggested_audio: failed }));
      let retried: string | undefined;
      let detailCalls = 0;
      server.use(
        http.post("/api/v1/audio/{clip_id}/retry", ({ params, response }) => {
          retried = params.clip_id;
          return response(200).json({ status: "generating", clip_id: params.clip_id });
        }),
        http.get("/api/v1/practice/rounds/{round_id}", ({ response }) => {
          detailCalls += 1;
          const audio =
            detailCalls < 2
              ? { status: "generating" as const, clip_id: failed.clip_id }
              : readyAudio();
          return response(200).json(roundDetail([attempt({ suggested_audio: audio })]));
        }),
      );
      const { user } = await renderScreen();
      await screen.findByText("term 1");
      await typeAndSubmit(user);

      await user.click(await screen.findByRole("button", { name: "Gerar áudio de novo" }));

      expect(retried).toBe(failed.clip_id);
      await vi.waitFor(() => {
        expect(
          screen.queryByRole("button", { name: "Gerar áudio de novo" }),
        ).not.toBeInTheDocument();
      });
      await act(() => vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS));
      await vi.waitFor(() => {
        expect(screen.getByRole("button", { name: AUDIO_NAME })).not.toHaveAttribute(
          "aria-disabled",
        );
      });
    });
  });
});
