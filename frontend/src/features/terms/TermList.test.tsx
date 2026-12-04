import { screen } from "@testing-library/react";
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
    ...overrides,
  };
}

/** Responde como a API: fatia `all` por `offset`/`limit` e registra as queries recebidas. */
function serveTerms(all: Item[]) {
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
        failed_count: 0,
        daily_limit_reached: false,
      });
    }),
  );
  return requests;
}

describe("TermList", () => {
  it("mostra texto com link, contagem de ocorrências e data de criação", async () => {
    const requests = serveTerms([item(1, { text: "give up" }), item(2, { occurrence_count: 1 })]);
    await renderWithRouter(<TermList q="" sort="recent" />);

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
    await renderWithRouter(<TermList q="" sort="recent" />);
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
    await renderWithRouter(<TermList q="give" sort="alpha" />);

    await screen.findByRole("link", { name: "term 1" });
    expect(requests[0]?.get("q")).toBe("give");
    expect(requests[0]?.get("sort")).toBe("alpha");
  });

  it("sem termos e sem busca, mostra o estado vazio com atalhos", async () => {
    serveTerms([]);
    await renderWithRouter(<TermList q="" sort="recent" />);

    expect(await screen.findByText("Você ainda não tem termos.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Capturar termo" })).toHaveAttribute(
      "href",
      "/capture",
    );
    expect(screen.getByRole("link", { name: "Importar lista" })).toHaveAttribute("href", "/import");
  });

  it("com busca sem resultado, mostra 'Nenhum termo encontrado.'", async () => {
    serveTerms([]);
    await renderWithRouter(<TermList q="xyz" sort="recent" />);

    expect(await screen.findByText("Nenhum termo encontrado.")).toBeInTheDocument();
    expect(screen.queryByText("Você ainda não tem termos.")).not.toBeInTheDocument();
  });

  it("mostra erro com opção de tentar novamente", async () => {
    server.use(
      http.get("/api/v1/terms", ({ response }) =>
        response.untyped(new Response(null, { status: 500 })),
      ),
    );
    await renderWithRouter(<TermList q="" sort="recent" />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível carregar os termos.",
    );
    serveTerms([item(1)]);
    await userEvent.setup().click(screen.getByRole("button", { name: "Tentar novamente" }));
    expect(await screen.findByRole("link", { name: "term 1" })).toBeInTheDocument();
  });
});
