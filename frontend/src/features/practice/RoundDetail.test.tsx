import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { audioPlayer } from "@/features/audio/audio-player";
import { POLL_INTERVAL_MS } from "@/features/enrichment/polling";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { DELETE_ROUND_TITLE, RoundDetail } from "./RoundDetail";
import { attempt, roundDetail, ROUND_ID, termId } from "./test-data";

const AUDIO_NAME = "Ouvir: I gave up because I was grumpy.";
const RECORDING_ID = "66666666-6666-4666-8666-666666666666";
const SECOND_ATTEMPT = "77777777-7777-4777-8777-777777777777";

type Detail = ReturnType<typeof roundDetail>;

function serveRound(...results: Detail[]) {
  let calls = 0;
  server.use(
    http.get("/api/v1/practice/rounds/{round_id}", ({ response }) => {
      calls += 1;
      const result = results[Math.min(calls - 1, results.length - 1)];
      return response(200).json(result ?? roundDetail([]));
    }),
  );
  return () => calls;
}

function twoAttempts(): Detail {
  const round = roundDetail([
    attempt({ text: "First try." }),
    attempt({
      id: SECOND_ATTEMPT,
      created_at: "2026-12-09T12:05:00Z",
      text: "Second try.",
      recording: {
        recording_id: RECORDING_ID,
        mime_type: "audio/webm",
        recorded_at: "2026-12-09T12:06:00Z",
      },
    }),
  ]);
  // Termo 2 excluído depois da rodada (RN-014).
  round.terms = round.terms.map((term) =>
    term.position === 2 ? { ...term, term_id: null } : term,
  );
  return round;
}

async function renderDetail() {
  const view = await renderWithRouter(<RoundDetail roundId={ROUND_ID} />, {
    path: `/practice/rounds/${ROUND_ID}`,
  });
  return { ...view, user: userEvent.setup() };
}

describe("RoundDetail", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("mostra os termos e todas as tentativas em ordem, sem envio nem gravação", async () => {
    serveRound(twoAttempts());
    await renderDetail();

    const attempts = await screen.findAllByRole("article");
    expect(attempts.map((item) => item.getAttribute("aria-label"))).toEqual([
      "Tentativa 1",
      "Tentativa 2",
    ]);
    expect(attempts[0]).toHaveTextContent("First try.");
    expect(attempts[1]).toHaveTextContent("Second try.");
    // Avaliação completa em cada tentativa.
    for (const item of attempts) {
      for (const block of ["Por termo", "Correções", "Versão sugerida", "Naturalidade"]) {
        expect(within(item).getByRole("region", { name: block })).toBeInTheDocument();
      }
    }
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Enviar" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Gravar|Regravar/ })).not.toBeInTheDocument();
  });

  it("termo com term_id tem link; termo excluído aparece só com o texto", async () => {
    serveRound(twoAttempts());
    await renderDetail();

    const link = await screen.findByRole("link", { name: "term 1" });
    expect(link).toHaveAttribute("href", `/terms/${termId(1)}`);
    expect(screen.queryByRole("link", { name: "term 2" })).not.toBeInTheDocument();
    expect(screen.getAllByText("term 2").length).toBeGreaterThan(0);
  });

  it("gravação da tentativa: só o botão de ouvir, com a URL do servidor", async () => {
    serveRound(twoAttempts());
    const playSpy = vi.spyOn(audioPlayer, "play").mockResolvedValue(undefined);
    const { user } = await renderDetail();

    const [first, second] = await screen.findAllByRole("article");
    if (first === undefined || second === undefined) throw new Error("faltam tentativas");
    expect(within(first).queryByRole("button", { name: "Ouvir gravação" })).not.toBeInTheDocument();
    await user.click(within(second).getByRole("button", { name: "Ouvir gravação" }));

    expect(playSpy).toHaveBeenCalledWith(
      `/api/v1/practice/recordings/${RECORDING_ID}`,
      expect.anything(),
    );
  });

  it("versão sugerida 'gerando' consulta a rodada até ficar pronta", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const generating = roundDetail([
      attempt({ suggested_audio: { status: "generating", clip_id: null } }),
    ]);
    const calls = serveRound(generating, generating, roundDetail([attempt()]));
    await renderDetail();

    const region = await screen.findByRole("region", { name: "Versão sugerida" });
    expect(within(region).getByRole("button", { name: AUDIO_NAME })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    await act(() => vi.advanceTimersByTimeAsync(2 * POLL_INTERVAL_MS));
    await vi.waitFor(() => {
      expect(within(region).getByRole("button", { name: AUDIO_NAME })).not.toHaveAttribute(
        "aria-disabled",
      );
    });

    const settled = calls();
    await act(() => vi.advanceTimersByTimeAsync(3 * POLL_INTERVAL_MS));
    expect(calls()).toBe(settled);
  });

  it("exclui após confirmar com o texto da RF-017 e volta ao histórico", async () => {
    serveRound(twoAttempts());
    let deleted: string | undefined;
    server.use(
      http.delete("/api/v1/practice/rounds/{round_id}", ({ params, response }) => {
        deleted = params.round_id;
        return response(204).empty();
      }),
    );
    const { router, user } = await renderDetail();

    await user.click(await screen.findByRole("button", { name: "Excluir rodada" }));
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent(DELETE_ROUND_TITLE);
    expect(deleted).toBeUndefined();
    await user.click(within(dialog).getByRole("button", { name: "Excluir" }));

    await vi.waitFor(() => {
      expect(router.state.location.pathname).toBe("/practice/history");
    });
    expect(deleted).toBe(ROUND_ID);
    expect(await screen.findByText("Rodada excluída.")).toBeInTheDocument();
  });

  it("cancelar a confirmação não exclui", async () => {
    serveRound(twoAttempts());
    let deleted = false;
    server.use(
      http.delete("/api/v1/practice/rounds/{round_id}", ({ response }) => {
        deleted = true;
        return response(204).empty();
      }),
    );
    const { router, user } = await renderDetail();

    await user.click(await screen.findByRole("button", { name: "Excluir rodada" }));
    const dialog = await screen.findByRole("alertdialog");
    await user.click(within(dialog).getByRole("button", { name: "Cancelar" }));

    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(deleted).toBe(false);
    expect(router.state.location.pathname).toBe(`/practice/rounds/${ROUND_ID}`);
  });

  it("falha ao excluir fecha a confirmação, avisa e fica no detalhe", async () => {
    serveRound(twoAttempts());
    server.use(
      http.delete("/api/v1/practice/rounds/{round_id}", ({ response }) =>
        response.untyped(HttpResponse.json({}, { status: 500 })),
      ),
    );
    const { router, user } = await renderDetail();

    await user.click(await screen.findByRole("button", { name: "Excluir rodada" }));
    await user.click(
      within(await screen.findByRole("alertdialog")).getByRole("button", { name: "Excluir" }),
    );

    expect(
      await screen.findByText("Não foi possível concluir a operação. Tente novamente."),
    ).toBeInTheDocument();
    expect(router.state.location.pathname).toBe(`/practice/rounds/${ROUND_ID}`);
  });

  it("rodada inexistente: mensagem e link para o histórico", async () => {
    server.use(
      http.get("/api/v1/practice/rounds/{round_id}", ({ response }) =>
        response.untyped(
          HttpResponse.json({ detail: { code: "practice_round_not_found" } }, { status: 404 }),
        ),
      ),
    );
    await renderDetail();

    expect(await screen.findByText("Rodada não encontrada.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Voltar para o histórico" })).toHaveAttribute(
      "href",
      "/practice/history",
    );
  });
});
