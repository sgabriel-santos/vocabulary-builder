import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { audioPlayer } from "@/features/audio/audio-player";
import { POLL_INTERVAL_MS } from "@/features/enrichment/polling";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { mockDesktop } from "@/test/viewport";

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

async function openDelete(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: "Ações da rodada" }));
  await user.click(await screen.findByRole("menuitem", { name: "Excluir rodada" }));
}

describe("RoundDetail", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("abre a última tentativa, sem envio nem gravação", async () => {
    serveRound(twoAttempts());
    await renderDetail();

    const tabs = await screen.findAllByRole("tab");
    expect(tabs.map((tab) => tab.textContent)).toEqual(["Tentativa 1", "Tentativa 2"]);
    expect(tabs[1]).toHaveAttribute("aria-selected", "true");
    const panel = screen.getByRole("tabpanel");
    expect(panel).toHaveTextContent("Second try.");
    expect(panel).not.toHaveTextContent("First try.");
    for (const block of ["Resumo", "Por termo", "Correções", "Versão sugerida"]) {
      expect(within(panel).getByRole("region", { name: block })).toBeInTheDocument();
    }
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Enviar" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Gravar|Regravar/ })).not.toBeInTheDocument();
  });

  it("no desktop, a frase e a versão sugerida vêm antes do resultado por termo", async () => {
    mockDesktop();
    serveRound(twoAttempts());
    await renderDetail();

    const panel = await screen.findByRole("tabpanel");
    const blocks = within(panel)
      .getAllByRole("region")
      .map(
        (region) => region.getAttribute("aria-label") ?? region.querySelector("h2")?.textContent,
      );
    expect(blocks).toEqual(["Versão sugerida", "Correções", "Resumo", "Por termo"]);
    expect(screen.getByText(/· 2 tentativas$/)).toBeInTheDocument();
  });

  it("muitas tentativas: as abas não encolhem e a rolagem começa na que abre", async () => {
    // O jsdom não faz layout.
    vi.spyOn(Element.prototype, "scrollWidth", "get").mockReturnValue(900);
    const many = Array.from({ length: 6 }, (_, index) =>
      attempt({ id: `77777777-7777-4777-8777-77777777777${String(index)}` }),
    );
    serveRound(roundDetail(many));
    await renderDetail();

    const list = await screen.findByRole("tablist");
    expect(list).toHaveClass("auto-cols-[minmax(max-content,1fr)]", "justify-start");
    expect(list).not.toHaveClass("justify-center");
    expect(list.scrollLeft).toBe(900);
  });

  it("trocar de aba mostra a outra tentativa", async () => {
    serveRound(twoAttempts());
    const { user } = await renderDetail();

    await user.click(await screen.findByRole("tab", { name: "Tentativa 1" }));

    const panel = screen.getByRole("tabpanel");
    expect(panel).toHaveTextContent("First try.");
    expect(panel).not.toHaveTextContent("Second try.");
  });

  it("termo com term_id tem link; termo excluído aparece só com o texto", async () => {
    serveRound(twoAttempts());
    await renderDetail();

    const link = await screen.findByRole("link", { name: "term 1" });
    expect(link).toHaveAttribute("href", `/terms/${termId(1)}`);
    expect(screen.queryByRole("link", { name: "term 2" })).not.toBeInTheDocument();
    expect(screen.getAllByText("term 2").length).toBeGreaterThan(0);
  });

  it("gravação da tentativa: só o botão de ouvir, junto da versão sugerida", async () => {
    serveRound(twoAttempts());
    const playSpy = vi.spyOn(audioPlayer, "play").mockResolvedValue(undefined);
    const { user } = await renderDetail();

    const suggested = await screen.findByRole("region", { name: "Versão sugerida" });
    await user.click(within(suggested).getByRole("button", { name: "Ouvir sua gravação" }));

    expect(playSpy).toHaveBeenCalledWith(
      `/api/v1/practice/recordings/${RECORDING_ID}`,
      expect.anything(),
    );
    await user.click(screen.getByRole("tab", { name: "Tentativa 1" }));
    expect(screen.queryByRole("button", { name: "Ouvir sua gravação" })).not.toBeInTheDocument();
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

  it("áudio pendente de uma tentativa fechada não é consultado", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const round = twoAttempts();
    round.attempts = round.attempts.map((item, index) =>
      index === 0 ? { ...item, suggested_audio: { status: "generating", clip_id: null } } : item,
    );
    const calls = serveRound(round);
    await renderDetail();
    await screen.findByRole("tabpanel");

    await act(() => vi.advanceTimersByTimeAsync(3 * POLL_INTERVAL_MS));

    expect(calls()).toBe(1);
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

    await openDelete(user);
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

    await openDelete(user);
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

    await openDelete(user);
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
