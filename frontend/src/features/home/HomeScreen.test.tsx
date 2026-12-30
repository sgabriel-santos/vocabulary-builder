import { onlineManager } from "@tanstack/react-query";
import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { reviewCard, session } from "@/features/review/test-data";
import { emptyProgress, http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { mockDesktop } from "@/test/viewport";

import { HomeScreen } from "./HomeScreen";

type Body = ReturnType<typeof session>;

const NO_COUNTS = {
  total: 0,
  new: 0,
  learning: 0,
  review: 0,
  mastered: 0,
  leech: 0,
  suspended: 0,
  processing: 0,
  failed: 0,
  unrecognized: 0,
  merge_pending: 0,
};
const COUNTS = { ...NO_COUNTS, total: 59, new: 6, learning: 14, review: 21, mastered: 18 };

function serve(body: Body, counts = COUNTS) {
  server.use(
    http.get("/api/v1/review/session", ({ response }) => response(200).json(body)),
    http.get("/api/v1/terms/counts", ({ response }) => response(200).json(counts)),
  );
}

function withGoal(remaining: number, beyond = 0, total = 12) {
  return session(remaining > 0 ? reviewCard() : null, {
    has_any_card: true,
    tomorrow_reviews: 7,
    tomorrow_new: 2,
    goal: { done: total - remaining, total, remaining, beyond },
  });
}

describe("HomeScreen", () => {
  it("conta sem termos mostra os três passos, a ofensiva e chega à captura", async () => {
    await renderWithRouter(<HomeScreen />);

    expect(
      await screen.findByRole("heading", { name: "Vamos montar seu vocabulário em inglês" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Adicionar primeiro termo" })).toHaveAttribute(
      "href",
      "/capture",
    );
    expect(screen.getByRole("link", { name: "Importar uma lista" })).toHaveAttribute(
      "href",
      "/import",
    );
    expect(await screen.findByText("Comece sua ofensiva")).toBeInTheDocument();
    expect(screen.queryByText("Seu vocabulário")).not.toBeInTheDocument();
  });

  it("com termos e sem cartão, avisa que está preparando", async () => {
    serve(session(null, { has_any_card: false }), { ...NO_COUNTS, total: 3, processing: 3 });
    await renderWithRouter(<HomeScreen />);

    expect(
      await screen.findByRole("heading", { name: "Preparando seus primeiros cartões" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ver termos" })).toHaveAttribute("href", "/terms");
  });

  it("os primeiros cartões aparecem sozinhos e as consultas param", async () => {
    // Só os intervalos: o MSW e o Testing Library precisam dos outros timers reais.
    vi.useFakeTimers({ toFake: ["setInterval", "clearInterval"] });
    onTestFinished(() => {
      vi.useRealTimers();
    });
    const requests = { session: 0, counts: 0 };
    let ready = false;
    server.use(
      http.get("/api/v1/review/session", ({ response }) => {
        requests.session += 1;
        return response(200).json(
          ready ? withGoal(3, 0, 3) : session(null, { has_any_card: false }),
        );
      }),
      http.get("/api/v1/terms/counts", ({ response }) => {
        requests.counts += 1;
        return response(200).json({ ...NO_COUNTS, total: 3, processing: ready ? 0 : 1 });
      }),
    );
    await renderWithRouter(<HomeScreen />);
    await screen.findByRole("heading", { name: "Preparando seus primeiros cartões" });
    expect(requests).toEqual({ session: 1, counts: 1 });

    await act(() => vi.advanceTimersByTimeAsync(3_000));
    await vi.waitFor(() => {
      expect(requests).toEqual({ session: 2, counts: 2 });
    });

    ready = true;
    await act(() => vi.advanceTimersByTimeAsync(3_000));
    expect(await screen.findByRole("link", { name: "Revisar · 3 cartões" })).toBeInTheDocument();
    await vi.waitFor(() => {
      expect(requests.counts).toBe(3);
    });

    const settled = { ...requests };
    await act(() => vi.advanceTimersByTimeAsync(9_000));
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(requests).toEqual(settled);
  });

  it("em andamento mostra a barra, o botão de revisar e o atalho da prática", async () => {
    window.localStorage.setItem("vocab.practice.termCount", "4");
    serve(withGoal(4));
    await renderWithRouter(<HomeScreen />);

    expect(await screen.findByRole("link", { name: "Revisar · 4 cartões" })).toHaveAttribute(
      "href",
      "/review",
    );
    expect(screen.getByRole("progressbar", { name: "Meta de hoje" })).toHaveAttribute(
      "aria-valuetext",
      "8 de 12 cartões",
    );
    expect(screen.getByRole("link", { name: /Escreva frases com 4 termos/ })).toHaveAttribute(
      "href",
      "/practice",
    );
    window.localStorage.clear();
  });

  it("usa o singular com um cartão", async () => {
    serve(withGoal(1, 0, 1), { ...NO_COUNTS, total: 1, new: 1 });
    await renderWithRouter(<HomeScreen />);

    expect(await screen.findByRole("link", { name: "Revisar · 1 cartão" })).toBeInTheDocument();
    expect(screen.getByText("1 termo")).toBeInTheDocument();
  });

  it("em dia mostra a previsão e a prática como ação principal", async () => {
    serve(withGoal(0));
    await renderWithRouter(<HomeScreen />);

    expect(await screen.findByText("Tudo em dia.")).toBeInTheDocument();
    expect(screen.getByText("Amanhã: cerca de 9 cartões")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Praticar com 3 termos" })).toHaveAttribute(
      "href",
      "/practice",
    );
    expect(screen.queryByRole("link", { name: /Revisar/ })).not.toBeInTheDocument();
  });

  it("sem cartão no dia não mostra a barra", async () => {
    serve(withGoal(0, 0, 0));
    await renderWithRouter(<HomeScreen />);

    expect(await screen.findByText("Tudo em dia.")).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
  });

  it("no limite oferece continuar", async () => {
    serve(withGoal(0, 9));
    await renderWithRouter(<HomeScreen />);

    expect(await screen.findByText("Limite de hoje atingido.")).toBeInTheDocument();
    expect(screen.queryByText("Tudo em dia.")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Continuar revisando · 9" })).toHaveAttribute(
      "href",
      "/review?extend=true",
    );
  });

  it("as contagens levam ao filtro e Problemáticos só aparece quando há algum", async () => {
    serve(withGoal(4));
    const first = await renderWithRouter(<HomeScreen />);

    expect(await screen.findByRole("link", { name: "14 Aprendendo" })).toHaveAttribute(
      "href",
      "/terms?mastery=learning",
    );
    expect(screen.getByText("59 termos")).toBeInTheDocument();
    expect(screen.queryByText("Problemáticos")).not.toBeInTheDocument();
    first.unmount();

    serve(withGoal(4), { ...COUNTS, leech: 2 });
    await renderWithRouter(<HomeScreen />);
    expect(await screen.findByRole("link", { name: "2 Problemáticos" })).toBeInTheDocument();
  });

  it("no desktop tem o título e os atalhos de prática e importação", async () => {
    mockDesktop();
    serve(withGoal(4));
    await renderWithRouter(<HomeScreen />);

    expect(await screen.findByRole("link", { name: "Ver os 59 termos" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Início" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Importar lista/ })).toHaveAttribute("href", "/import");
  });

  const fail = () => HttpResponse.json({}, { status: 500 });
  const PATHS = {
    progress: "/api/v1/progress",
    counts: "/api/v1/terms/counts",
    session: "/api/v1/review/session",
  } as const;
  type Block = keyof typeof PATHS;

  /** As consultas de `blocks` falham até `recover`; conta as requisições de todas. */
  function failing(...blocks: Block[]) {
    let down = true;
    const calls = { progress: 0, counts: 0, session: 0 };
    const reply = (block: Block, body: unknown) => {
      calls[block] += 1;
      return down && blocks.includes(block) ? fail() : HttpResponse.json(body as object);
    };
    server.use(
      http.get(PATHS.progress, ({ response }) =>
        response.untyped(reply("progress", emptyProgress())),
      ),
      http.get(PATHS.counts, ({ response }) => response.untyped(reply("counts", COUNTS))),
      http.get(PATHS.session, ({ response }) => response.untyped(reply("session", withGoal(4)))),
    );
    return {
      calls,
      recover: () => {
        down = false;
      },
    };
  }

  it.each<{ blocks: Block[] }>([
    { blocks: ["progress"] },
    { blocks: ["counts"] },
    { blocks: ["session"] },
    { blocks: ["progress", "counts"] },
    { blocks: ["progress", "session"] },
    { blocks: ["counts", "session"] },
    { blocks: ["progress", "counts", "session"] },
  ])("um aviso só para $blocks, e só o que falhou é refeito", async ({ blocks }) => {
    const { calls, recover } = failing(...blocks);
    await renderWithRouter(<HomeScreen />);
    const user = userEvent.setup();
    const shown = {
      progress: () => screen.queryByText("Comece sua ofensiva"),
      counts: () => screen.queryByText("59 termos"),
      session: () => screen.queryByRole("link", { name: "Revisar · 4 cartões" }),
    };

    await vi.waitFor(() => {
      for (const block of Object.keys(PATHS) as Block[]) {
        if (blocks.includes(block)) expect(shown[block]()).not.toBeInTheDocument();
        else expect(shown[block]()).toBeInTheDocument();
      }
      expect(screen.getAllByRole("alert")).toHaveLength(1);
    });
    expect(screen.getByRole("alert")).toHaveTextContent(
      "O Nexo não respondeuParte das informações não carregou. Espere alguns segundos e tente de novo.",
    );

    recover();
    const before = { ...calls };
    await user.click(screen.getByRole("button", { name: "Tentar de novo" }));
    await vi.waitFor(() => {
      for (const block of Object.keys(PATHS) as Block[]) {
        expect(shown[block]()).toBeInTheDocument();
        expect(calls[block] - before[block]).toBe(blocks.includes(block) ? 1 : 0);
      }
    });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("sem internet avisa, e os blocos aparecem sozinhos quando a rede volta", async () => {
    const onLine = vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    onTestFinished(() => {
      onLine.mockRestore();
      onlineManager.setOnline(true);
    });
    const { recover } = failing("progress", "counts");
    await renderWithRouter(<HomeScreen />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Você está sem internetParte das informações não carregou. Quando a conexão voltar, elas aparecem sozinhas.",
    );
    expect(await screen.findByRole("link", { name: "Revisar · 4 cartões" })).toBeInTheDocument();

    recover();
    act(() => {
      onlineManager.setOnline(false);
      onLine.mockReturnValue(true);
      onlineManager.setOnline(true);
    });
    expect(await screen.findByText("Comece sua ofensiva")).toBeInTheDocument();
    expect(await screen.findByText("59 termos")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
