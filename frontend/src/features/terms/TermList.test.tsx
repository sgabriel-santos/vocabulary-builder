import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { components } from "@/api/schema";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { PAGE_SIZE, TermList } from "./TermList";

type Item = components["schemas"]["TermListItemResponse"];

function item(n: number, overrides: Partial<Item> = {}): Item {
  return {
    id: `01900000-0000-7000-8000-${String(n).padStart(12, "0")}`,
    text: `term ${String(n)}`,
    occurrence_count: 2,
    created_at: "2026-03-05T12:00:00Z",
    last_seen_at: "2026-03-05T12:00:00Z",
    status: "ready",
    term_type: null,
    main_translation: null,
    merge_pending: false,
    review: null,
    ...overrides,
  };
}

/** Responde como a API: fatia `all` por `offset`/`limit` e registra as queries recebidas. */
function serveTerms(all: Item[], { failedCount = 0, dailyLimitReached = false } = {}) {
  const requests: URLSearchParams[] = [];
  server.use(
    http.get("/api/v1/terms", ({ request, response }) => {
      const params = new URL(request.url).searchParams;
      requests.push(params);
      const offset = Number(params.get("offset") ?? 0);
      const limit = Number(params.get("limit") ?? PAGE_SIZE);
      return response(200).json({
        items: all.slice(offset, offset + limit),
        total: all.length,
        failed_count: failedCount,
        daily_limit_reached: dailyLimitReached,
      });
    }),
  );
  return requests;
}

describe("TermList", () => {
  it("mostra texto com link, contagem de ocorrências e data de criação", async () => {
    const requests = serveTerms([item(1, { text: "give up" }), item(2, { occurrence_count: 1 })]);
    await renderWithRouter(<TermList q="" sort="recent" status="all" mastery="all" />);

    const link = await screen.findByRole("link", { name: "give up" });
    expect(link).toHaveAttribute("href", `/terms/${item(1).id}`);
    const rows = screen.getAllByRole("listitem");
    expect(rows[0]).toHaveTextContent("2 ocorrências · 05/03/2026");
    expect(rows[1]).toHaveTextContent("1 ocorrência · 05/03/2026");
    expect(Object.fromEntries(requests[0] ?? [])).toEqual({
      sort: "recent",
      limit: String(PAGE_SIZE),
      offset: "0",
    });
  });

  it("carrega mais com o offset correto e some ao atingir o total", async () => {
    const all = Array.from({ length: PAGE_SIZE + 3 }, (_, i) => item(i));
    const requests = serveTerms(all);
    await renderWithRouter(<TermList q="" sort="recent" status="all" mastery="all" />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Carregar mais" }));

    await vi.waitFor(() => {
      expect(screen.getAllByRole("listitem")).toHaveLength(PAGE_SIZE + 3);
    });
    expect(requests.map((params) => params.get("offset"))).toEqual(["0", String(PAGE_SIZE)]);
    expect(screen.queryByRole("button", { name: "Carregar mais" })).not.toBeInTheDocument();
  });

  it("envia a busca e a ordenação", async () => {
    const requests = serveTerms([item(1)]);
    await renderWithRouter(<TermList q="give" sort="alpha" status="all" mastery="all" />);

    await screen.findByRole("link", { name: "term 1" });
    expect(requests[0]?.get("q")).toBe("give");
    expect(requests[0]?.get("sort")).toBe("alpha");
  });

  it("sem termos e sem busca, mostra o estado vazio com atalhos", async () => {
    serveTerms([]);
    await renderWithRouter(<TermList q="" sort="recent" status="all" mastery="all" />);

    expect(await screen.findByText("Você ainda não tem termos.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Capturar termo" })).toHaveAttribute(
      "href",
      "/capture",
    );
    expect(screen.getByRole("link", { name: "Importar lista" })).toHaveAttribute("href", "/import");
  });

  it("com busca sem resultado, mostra 'Nenhum termo encontrado.'", async () => {
    serveTerms([]);
    await renderWithRouter(<TermList q="xyz" sort="recent" status="all" mastery="all" />);

    expect(await screen.findByText("Nenhum termo encontrado.")).toBeInTheDocument();
    expect(screen.queryByText("Você ainda não tem termos.")).not.toBeInTheDocument();
  });

  it("mostra tipo e tradução principal e os selos de status", async () => {
    serveTerms([
      item(1, { text: "give up", term_type: "phrasal_verb", main_translation: "desistir" }),
      item(2, { text: "gave up", status: "ready", merge_pending: true }),
      item(3, { text: "bank", status: "enriching" }),
      item(4, { text: "asdf", status: "unrecognized" }),
      item(5, { text: "oops", status: "failed" }),
    ]);
    await renderWithRouter(<TermList q="" sort="recent" status="all" mastery="all" />);

    await screen.findByRole("link", { name: "give up" });
    const [giveUp, gaveUp, bank, asdf, oops] = screen
      .getAllByRole("listitem")
      .map((row) => within(row));
    expect(giveUp?.getByText("phrasal verb · desistir")).toBeInTheDocument();
    expect(gaveUp?.getByText("Fusão pendente")).toBeInTheDocument();
    expect(bank?.getByText("Processando")).toBeInTheDocument();
    expect(asdf?.getByText("Não reconhecido")).toBeInTheDocument();
    expect(oops?.getByText("Falhou")).toBeInTheDocument();
  });

  it("mostra domínio e força ao lado dos selos da E2; sem cartão, nada", async () => {
    serveTerms([
      item(1, {
        text: "give up",
        status: "enriching",
        review: { mastery: "review", strength: 3, suspended: false, due_in_days: 2 },
      }),
      item(2, {
        text: "bank",
        review: { mastery: "leech", strength: 1, suspended: true, due_in_days: -1 },
      }),
      item(3, { text: "asdf" }),
    ]);
    await renderWithRouter(<TermList q="" sort="recent" status="all" mastery="all" />);

    await screen.findByRole("link", { name: "give up" });
    const [giveUp, bank, asdf] = screen.getAllByRole("listitem").map((row) => within(row));
    expect(giveUp?.getByText("Em revisão")).toBeInTheDocument();
    expect(giveUp?.getByText("Processando")).toBeInTheDocument();
    expect(giveUp?.getByRole("img", { name: "Força 3 de 5" })).toBeInTheDocument();
    expect(bank?.getByText("Suspenso")).toBeInTheDocument();
    expect(bank?.queryByText("Problemático")).not.toBeInTheDocument();
    expect(asdf?.queryByRole("img", { name: /Força/ })).not.toBeInTheDocument();
  });

  it("envia o filtro de domínio e o omite quando é 'all'", async () => {
    const requests = serveTerms([]);
    const { unmount } = await renderWithRouter(
      <TermList q="" sort="recent" status="ready" mastery="suspended" />,
    );
    expect(await screen.findByText("Nenhum termo encontrado.")).toBeInTheDocument();
    expect(requests[0]?.get("mastery")).toBe("suspended");
    expect(requests[0]?.get("status")).toBe("ready");
    unmount();

    await renderWithRouter(<TermList q="" sort="recent" status="all" mastery="all" />);
    await screen.findByText("Você ainda não tem termos.");
    expect(requests[1]?.has("mastery")).toBe(false);
  });

  it("envia o filtro de status e o omite quando é 'all'", async () => {
    const requests = serveTerms([]);
    const { unmount } = await renderWithRouter(
      <TermList q="" sort="recent" status="merge_pending" mastery="all" />,
    );
    expect(await screen.findByText("Nenhum termo encontrado.")).toBeInTheDocument();
    expect(requests[0]?.get("status")).toBe("merge_pending");
    unmount();

    await renderWithRouter(<TermList q="" sort="recent" status="all" mastery="all" />);
    await screen.findByText("Você ainda não tem termos.");
    expect(requests[1]?.has("status")).toBe(false);
  });

  it("avisa do limite diário só quando há termo em processamento", async () => {
    serveTerms([item(1, { status: "pending" })], { dailyLimitReached: true });
    const { unmount } = await renderWithRouter(
      <TermList q="" sort="recent" status="all" mastery="all" />,
    );
    expect(
      await screen.findByText(
        "Limite diário atingido; os termos restantes serão processados amanhã.",
      ),
    ).toBeInTheDocument();
    unmount();

    serveTerms([item(1)], { dailyLimitReached: true });
    await renderWithRouter(<TermList q="" sort="recent" status="all" mastery="all" />);
    await screen.findByRole("link", { name: "term 1" });
    expect(screen.queryByText(/Limite diário atingido/)).not.toBeInTheDocument();
  });

  it("reprocessa os termos com falha e mostra a contagem", async () => {
    let calls = 0;
    serveTerms([item(1, { status: "failed" })], { failedCount: 2 });
    server.use(
      http.post("/api/v1/terms/reprocess-failed", ({ response }) => {
        calls += 1;
        return response(200).json({ requeued: 2 });
      }),
    );
    await renderWithRouter(<TermList q="" sort="recent" status="all" mastery="all" />);

    await userEvent
      .setup()
      .click(await screen.findByRole("button", { name: "Reprocessar com falha (2)" }));

    expect(await screen.findByText("2 termos reenviados para processamento.")).toBeInTheDocument();
    expect(calls).toBe(1);
  });

  it("sem termos com falha, não oferece reprocessar", async () => {
    serveTerms([item(1)]);
    await renderWithRouter(<TermList q="" sort="recent" status="all" mastery="all" />);

    await screen.findByRole("link", { name: "term 1" });
    expect(screen.queryByRole("button", { name: /Reprocessar com falha/ })).not.toBeInTheDocument();
  });

  it("reprocessar com o limite atingido mostra a mensagem com o valor", async () => {
    serveTerms([item(1, { status: "failed" })], { failedCount: 1 });
    server.use(
      http.post("/api/v1/terms/reprocess-failed", ({ response }) =>
        response(409).json({
          detail: { code: "daily_limit_reached", spent: "0.51", limit: "0.50" },
        }),
      ),
    );
    await renderWithRouter(<TermList q="" sort="recent" status="all" mastery="all" />);

    await userEvent
      .setup()
      .click(await screen.findByRole("button", { name: "Reprocessar com falha (1)" }));

    expect(
      await screen.findByText(
        "Limite diário de IA atingido (US$ 0,50). O enriquecimento volta amanhã ou ao aumentar o limite.",
      ),
    ).toBeInTheDocument();
  });

  describe("atualização automática", () => {
    beforeEach(() => {
      vi.useFakeTimers({ shouldAdvanceTime: true });
    });
    afterEach(() => {
      vi.useRealTimers();
    });

    it("refaz a consulta a cada 3 s enquanto há termo em processamento", async () => {
      const requests = serveTerms([item(1, { status: "pending" })]);
      await renderWithRouter(<TermList q="" sort="recent" status="all" mastery="all" />);
      await screen.findByRole("link", { name: "term 1" });

      await act(() => vi.advanceTimersByTimeAsync(3000));

      await vi.waitFor(() => {
        expect(requests.length).toBeGreaterThanOrEqual(2);
      });
    });

    it("não refaz a consulta sem termo em processamento", async () => {
      const requests = serveTerms([item(1)]);
      await renderWithRouter(<TermList q="" sort="recent" status="all" mastery="all" />);
      await screen.findByRole("link", { name: "term 1" });

      await act(() => vi.advanceTimersByTimeAsync(6000));

      expect(requests).toHaveLength(1);
    });
  });

  it("mostra erro com opção de tentar novamente", async () => {
    server.use(
      http.get("/api/v1/terms", ({ response }) =>
        response.untyped(new Response(null, { status: 500 })),
      ),
    );
    await renderWithRouter(<TermList q="" sort="recent" status="all" mastery="all" />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível carregar os termos.",
    );
    serveTerms([item(1)]);
    await userEvent.setup().click(screen.getByRole("button", { name: "Tentar novamente" }));
    expect(await screen.findByRole("link", { name: "term 1" })).toBeInTheDocument();
  });
});
