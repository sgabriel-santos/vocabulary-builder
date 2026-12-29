import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { onTestFinished } from "vitest";

import type { components } from "@/api/schema";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { mockDesktop } from "@/test/viewport";

import type { TermListSearch } from "./search-params";
import { PAGE_SIZE, TermList } from "./TermList";
import { termDetail } from "./test-data";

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
function serveTerms(
  all: Item[],
  { failedCount = 0, aiBlock = null as "daily_limit" | "paused" | null } = {},
) {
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
        ai_block: aiBlock,
      });
    }),
  );
  return requests;
}

const COUNTS = {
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

async function renderList(search: Partial<TermListSearch> = {}) {
  const onSearchChange = vi.fn();
  const props = { q: "", sort: "recent", status: "all", mastery: "all", ...search } as const;
  const result = await renderWithRouter(<TermList {...props} onSearchChange={onSearchChange} />);
  return { ...result, onSearchChange };
}

describe("TermList", () => {
  it("mostra termo com link, tradução e força", async () => {
    const requests = serveTerms([
      item(1, {
        text: "give up",
        main_translation: "desistir",
        review: { mastery: "review", strength: 3, suspended: false, due_in_days: 2 },
      }),
    ]);
    await renderList();

    const link = await screen.findByRole("link", { name: /give up/ });
    expect(link).toHaveAttribute("href", `/terms/${item(1).id}`);
    expect(link).toHaveTextContent("desistir");
    expect(within(link).getByRole("img", { name: "Força 3 de 5" })).toBeInTheDocument();
    expect(screen.queryByText("Em revisão")).not.toBeInTheDocument();
    expect(Object.fromEntries(requests[0] ?? [])).toEqual({
      sort: "recent",
      limit: String(PAGE_SIZE),
      offset: "0",
    });
  });

  it("carrega mais com o offset correto e some ao atingir o total", async () => {
    const all = Array.from({ length: PAGE_SIZE + 3 }, (_, i) => item(i));
    const requests = serveTerms(all);
    await renderList();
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
    await renderList({ q: "give", sort: "alpha" });

    await screen.findByRole("link", { name: "term 1" });
    expect(requests[0]?.get("q")).toBe("give");
    expect(requests[0]?.get("sort")).toBe("alpha");
  });

  it("sem termos e sem busca, mostra o estado vazio com atalhos e sem filtros", async () => {
    serveTerms([]);
    await renderList();

    expect(
      await screen.findByRole("heading", { name: "Seu vocabulário começa aqui" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Adicionar termo" })).toHaveAttribute(
      "href",
      "/capture",
    );
    expect(screen.getByRole("link", { name: "Importar uma lista" })).toHaveAttribute(
      "href",
      "/import",
    );
    expect(screen.queryByRole("searchbox")).not.toBeInTheDocument();
  });

  it("com busca sem resultado, oferece adicionar o termo ou limpar a busca", async () => {
    serveTerms([]);
    const { onSearchChange } = await renderList({ q: "xyz" });

    expect(
      await screen.findByRole("heading", { name: "Nenhum termo com “xyz”" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Adicionar “xyz”" })).toHaveAttribute(
      "href",
      "/capture?term=xyz",
    );
    await userEvent.setup().click(screen.getByRole("button", { name: "Limpar busca" }));
    expect(onSearchChange).toHaveBeenCalledWith({ q: "" });
  });

  it("com busca e filtro sem resultado, oferece sair do filtro em vez de adicionar", async () => {
    serveTerms([]);
    const { onSearchChange } = await renderList({ q: "give up", mastery: "new" });

    expect(
      await screen.findByRole("heading", { name: "Nenhum termo com “give up” neste filtro" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Adicionar/ })).not.toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Ver todos" }));
    expect(onSearchChange).toHaveBeenCalledWith({ status: "all", mastery: "all" });
    await user.click(screen.getByRole("button", { name: "Limpar busca" }));
    expect(onSearchChange).toHaveBeenCalledWith({ q: "" });
  });

  it("as contagens dos filtros não dependem da busca", async () => {
    serveTerms([item(1)]);
    const queries: string[] = [];
    server.use(
      http.get("/api/v1/terms/counts", ({ request, response }) => {
        queries.push(new URL(request.url).search);
        return response(200).json({ ...COUNTS, total: 59, new: 6 });
      }),
    );
    await renderList({ q: "give" });

    expect(await screen.findByRole("button", { name: "Todos · 59" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Novos · 6" })).toBeInTheDocument();
    expect(queries).toEqual([""]);
  });

  it("URL antiga com filtro sem chip continua filtrando e mostra 'Ver todos'", async () => {
    const requests = serveTerms([item(1)]);
    const { onSearchChange } = await renderList({ mastery: "no_card" });

    await screen.findByRole("link", { name: "term 1" });
    expect(requests[0]?.get("mastery")).toBe("no_card");
    expect(screen.queryByRole("button", { pressed: true })).not.toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Ver todos" }));
    expect(onSearchChange).toHaveBeenCalledWith({ status: "all", mastery: "all" });
  });

  it("mostra os selos das situações especiais no lugar das barras, sem 'Em revisão'", async () => {
    const review = { mastery: "review", strength: 3, suspended: false, due_in_days: 2 } as const;
    serveTerms([
      item(1, { text: "a", status: "pending" }),
      item(2, { text: "b", status: "enriching", review }),
      item(3, { text: "c", status: "failed" }),
      item(4, { text: "d", status: "unrecognized" }),
      item(5, { text: "e", merge_pending: true }),
      item(6, { text: "f", review: { ...review, suspended: true } }),
      item(7, { text: "g" }),
    ]);
    await renderList();

    await screen.findByRole("link", { name: /Na fila/ });
    const rows = screen.getAllByRole("listitem");
    expect(rows.map((row) => row.textContent)).toEqual([
      "aFica pronto em instantesNa fila",
      "bFica pronto em instantesPreparando…",
      "cNão foi possível prepararFalhou",
      "dConfira a grafiaNão reconhecido",
      "eFusão pendente",
      "fSuspenso",
      "g",
    ]);
    expect(screen.queryByRole("img", { name: /Força/ })).not.toBeInTheDocument();
  });

  it("envia o filtro de domínio e o omite quando é 'all'", async () => {
    const requests = serveTerms([]);
    const { unmount } = await renderList({ status: "ready", mastery: "suspended" });
    expect(await screen.findByText("Nenhum termo neste filtro")).toBeInTheDocument();
    expect(requests[0]?.get("mastery")).toBe("suspended");
    expect(requests[0]?.get("status")).toBe("ready");
    unmount();

    await renderList();
    await screen.findByText("Seu vocabulário começa aqui");
    expect(requests[1]?.has("mastery")).toBe(false);
  });

  it("envia o filtro de status e o omite quando é 'all'", async () => {
    const requests = serveTerms([]);
    const { unmount } = await renderList({ status: "merge_pending" });
    expect(await screen.findByText("Nenhum termo neste filtro")).toBeInTheDocument();
    expect(requests[0]?.get("status")).toBe("merge_pending");
    unmount();

    await renderList();
    await screen.findByText("Seu vocabulário começa aqui");
    expect(requests[1]?.has("status")).toBe(false);
  });

  it("limite da pessoa: avisa com termo em processamento e leva ao uso", async () => {
    serveTerms([item(1, { status: "pending" })], { aiBlock: "daily_limit" });
    const { unmount } = await renderList();
    expect(
      await screen.findByText("Você atingiu o limite diário de uso da IA"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Seus termos novos ficam prontos a partir de amanhã."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ver uso" })).toHaveAttribute("href", "/settings#ai");
    unmount();

    serveTerms([item(1)], { aiBlock: "daily_limit" });
    await renderList();
    await screen.findByRole("link", { name: "term 1" });
    expect(screen.queryByText(/limite diário/)).not.toBeInTheDocument();
  });

  it.each([
    ["daily_limit", "Fica pronto a partir de amanhã"],
    ["paused", "Fica pronto quando a IA voltar"],
  ] as const)("bloqueio %s: só o termo na fila muda de texto", async (aiBlock, text) => {
    const terms = [item(1, { status: "pending" }), item(2, { status: "enriching" })];
    serveTerms(terms, { aiBlock });
    const { unmount } = await renderList();
    expect(await screen.findByText(text)).toBeInTheDocument();
    expect(screen.getByText("Fica pronto em instantes")).toBeInTheDocument();
    unmount();

    mockDesktop();
    await renderList();
    expect(await screen.findByRole("cell", { name: text })).toBeInTheDocument();
  });

  it("IA em pausa: avisa sem o botão", async () => {
    serveTerms([item(1, { status: "pending" })], { aiBlock: "paused" });
    await renderList();

    expect(await screen.findByText("A IA está em pausa por enquanto")).toBeInTheDocument();
    expect(
      screen.getByText("Seus termos estão guardados e as revisões continuam."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Ver uso" })).not.toBeInTheDocument();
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
    await renderList();

    await userEvent.setup().click(await screen.findByRole("button", { name: "Tentar de novo" }));

    expect(await screen.findByText("2 termos reenviados para processamento.")).toBeInTheDocument();
    expect(calls).toBe(1);
  });

  it("sem termos com falha, não oferece reprocessar", async () => {
    serveTerms([item(1)]);
    await renderList();

    await screen.findByRole("link", { name: "term 1" });
    expect(screen.queryByRole("button", { name: "Tentar de novo" })).not.toBeInTheDocument();
  });

  it("reprocessar com o limite atingido mostra o aviso sem valores", async () => {
    serveTerms([item(1, { status: "failed" })], { failedCount: 1 });
    server.use(
      http.post("/api/v1/terms/reprocess-failed", ({ response }) =>
        response(409).json({
          detail: { code: "daily_limit_reached" },
        }),
      ),
    );
    await renderList();

    await userEvent.setup().click(await screen.findByRole("button", { name: "Tentar de novo" }));

    expect(
      await screen.findByText("Você atingiu o limite diário de uso da IA"),
    ).toBeInTheDocument();
    expect(screen.getByText("Tente de novo amanhã.")).toBeInTheDocument();
    expect(screen.queryByText(/US\$/)).not.toBeInTheDocument();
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
      await renderList();
      await screen.findByRole("link", { name: /term 1/ });

      await act(() => vi.advanceTimersByTimeAsync(3000));

      await vi.waitFor(() => {
        expect(requests.length).toBeGreaterThanOrEqual(2);
      });
    });

    it("não refaz a consulta sem termo em processamento", async () => {
      const requests = serveTerms([item(1)]);
      await renderList();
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
    await renderList();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível carregar os termos",
    );
    serveTerms([item(1)]);
    await userEvent.setup().click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByRole("link", { name: "term 1" })).toBeInTheDocument();
  });

  describe("desktop", () => {
    const review = { mastery: "review", strength: 4, suspended: false, due_in_days: 15 } as const;
    const items = [
      item(1, { text: "reliable", main_translation: "confiável", review }),
      item(2, { text: "turn down" }),
    ];

    function serveDetails() {
      server.use(
        http.get("/api/v1/terms/{term_id}", ({ params, response }) => {
          const found = items.find((candidate) => candidate.id === params.term_id);
          return response(200).json(termDetail({ id: params.term_id, text: found?.text ?? "?" }));
        }),
      );
    }

    it("mostra a tabela com próxima revisão e data de captura", async () => {
      mockDesktop(1100);
      serveTerms(items);
      await renderList();

      await screen.findByRole("table");
      expect(screen.getAllByRole("columnheader").map((header) => header.textContent)).toEqual([
        "Termo",
        "Tradução",
        "Força",
        "Próxima revisão",
        "Capturado",
      ]);
      const [, first, second] = screen.getAllByRole("row");
      expect(first).toHaveTextContent("reliableconfiávelem 15 dias05/03");
      expect(second).toHaveTextContent("turn down—05/03");
    });

    it("abaixo de 1280 px não há painel e a linha abre o detalhe", async () => {
      mockDesktop(1100);
      serveTerms(items);
      await renderList({ selected: item(2).id });

      expect(await screen.findByRole("link", { name: "reliable" })).toHaveAttribute(
        "href",
        `/terms/${item(1).id}`,
      );
      expect(
        screen.queryByRole("complementary", { name: "Termo selecionado" }),
      ).not.toBeInTheDocument();
    });

    it("a seleção fica na URL e abre o termo no painel", async () => {
      mockDesktop();
      serveTerms(items);
      serveDetails();
      await renderList({ selected: item(2).id });

      const panel = await screen.findByRole("complementary", { name: "Termo selecionado" });
      expect(await within(panel).findByRole("heading", { name: "turn down" })).toBeInTheDocument();
      expect(within(panel).getByRole("link", { name: "Abrir termo completo" })).toHaveAttribute(
        "href",
        `/terms/${item(2).id}`,
      );
      expect(screen.getByRole("link", { name: "turn down" })).toHaveAttribute(
        "aria-current",
        "true",
      );
      expect(screen.getByRole("link", { name: "reliable" }).getAttribute("href")).toContain(
        `selected=${item(1).id}`,
      );
    });

    it("selecionar uma linha não rola a página para o topo", async () => {
      mockDesktop();
      serveTerms(items);
      serveDetails();
      const scrollTo = vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
      onTestFinished(() => {
        scrollTo.mockRestore();
      });
      const { router } = await renderList();
      const link = await screen.findByRole("link", { name: "turn down" });
      scrollTo.mockClear();

      await userEvent.setup().click(link);

      await vi.waitFor(() => {
        expect(router.state.status).toBe("idle");
        expect(router.state.resolvedLocation?.search).toMatchObject({ selected: item(2).id });
      });
      expect(scrollTo).not.toHaveBeenCalled();
    });

    it("termo selecionado excluído ou fora do filtro: o painel mostra o primeiro", async () => {
      mockDesktop();
      serveTerms(items);
      serveDetails();
      await renderList({ selected: item(9).id });

      const panel = await screen.findByRole("complementary", { name: "Termo selecionado" });
      expect(await within(panel).findByRole("heading", { name: "reliable" })).toBeInTheDocument();
    });

    it("sem resultado, não há painel", async () => {
      mockDesktop();
      serveTerms([]);
      await renderList({ q: "xyz", selected: item(1).id });

      await screen.findByRole("heading", { name: "Nenhum termo com “xyz”" });
      expect(
        screen.queryByRole("complementary", { name: "Termo selecionado" }),
      ).not.toBeInTheDocument();
    });
  });
});
