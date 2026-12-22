import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { ROUNDS_PAGE_SIZE, RoundList } from "./RoundList";
import { roundSummary } from "./test-data";

function serveRounds(total: number, items = [roundSummary(1)]) {
  const queries: URLSearchParams[] = [];
  server.use(
    http.get("/api/v1/practice/rounds", ({ request, response }) => {
      queries.push(new URL(request.url).searchParams);
      return response(200).json({ items, total });
    }),
  );
  return queries;
}

async function renderList(page = 1) {
  const onPageChange = vi.fn();
  const view = await renderWithRouter(<RoundList page={page} onPageChange={onPageChange} />, {
    path: "/practice/history",
  });
  return { ...view, onPageChange, user: userEvent.setup() };
}

describe("RoundList", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date("2026-12-22T12:00:00Z"));
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  it("mostra data, termos, texto e naturalidade da última tentativa, na ordem da API", async () => {
    serveRounds(2, [
      roundSummary(2, {
        created_at: "2026-12-09T15:30:00Z",
        terms: [
          { position: 1, term_id: null, text: "give up" },
          { position: 2, term_id: "x", text: "grumpy" },
        ],
        last_attempt: { text: "I gave up because I was grumpy.", naturalness: "awkward" },
        attempt_count: 2,
      }),
      roundSummary(1, { last_attempt: { text: "Older one.", naturalness: "forced" } }),
    ]);
    await renderList();

    const items = await screen.findAllByRole("listitem");
    expect(items).toHaveLength(2);
    const [newest, oldest] = items;
    expect(newest).toHaveTextContent("give up · grumpy");
    expect(newest).toHaveTextContent("I gave up because I was grumpy.");
    expect(newest).toHaveTextContent("Compreensível, mas estranho");
    expect(newest).toHaveTextContent("2 tentativas");
    expect(newest).toHaveTextContent("09/12, ");
    expect(oldest).toHaveTextContent("Older one.");
    expect(oldest).toHaveTextContent("Forçado");
    expect(oldest).toHaveTextContent("1 tentativa");
  });

  it("cada rodada leva ao detalhe", async () => {
    serveRounds(1);
    const { router, user } = await renderList();

    await user.click(await screen.findByRole("link", { name: /sentence 1/ }));

    expect(router.state.location.pathname).toBe(`/practice/rounds/${roundSummary(1).id}`);
  });

  it("pede a página com limit e offset e navega entre páginas", async () => {
    const queries = serveRounds(ROUNDS_PAGE_SIZE * 2 + 1);
    const { onPageChange, user } = await renderList(2);

    const nav = await screen.findByRole("navigation", { name: "Páginas" });
    expect(nav).toHaveTextContent("2 de 3");
    expect(queries[0]?.get("limit")).toBe(String(ROUNDS_PAGE_SIZE));
    expect(queries[0]?.get("offset")).toBe(String(ROUNDS_PAGE_SIZE));

    await user.click(within(nav).getByRole("button", { name: "Próxima" }));
    expect(onPageChange).toHaveBeenLastCalledWith(3);
    await user.click(within(nav).getByRole("button", { name: "Anterior" }));
    expect(onPageChange).toHaveBeenLastCalledWith(1);
  });

  it("sem paginação quando cabe numa página", async () => {
    serveRounds(1);
    await renderList();

    await screen.findByText("sentence 1");
    expect(screen.queryByRole("navigation", { name: "Páginas" })).not.toBeInTheDocument();
  });

  it("primeira página desativa 'Anterior' e a última desativa 'Próxima'", async () => {
    serveRounds(ROUNDS_PAGE_SIZE + 1);
    await renderList(1);

    const nav = await screen.findByRole("navigation", { name: "Páginas" });
    expect(within(nav).getByRole("button", { name: "Anterior" })).toBeDisabled();
    expect(within(nav).getByRole("button", { name: "Próxima" })).toBeEnabled();
  });

  it("página além do fim: mensagem e 'Anterior' volta para a última", async () => {
    serveRounds(ROUNDS_PAGE_SIZE + 1, []);
    const { onPageChange, user } = await renderList(9);

    expect(await screen.findByText("Nenhuma rodada nesta página.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Anterior" }));
    expect(onPageChange).toHaveBeenLastCalledWith(2);
  });

  it("histórico vazio leva para a prática", async () => {
    serveRounds(0, []);
    await renderList();

    expect(await screen.findByText("Você ainda não praticou")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Praticar agora" })).toHaveAttribute(
      "href",
      "/practice",
    );
  });

  it("falha ao carregar oferece tentar de novo", async () => {
    server.use(
      http.get("/api/v1/practice/rounds", ({ response }) =>
        response.untyped(HttpResponse.json({}, { status: 500 })),
      ),
    );
    await renderList();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível carregar o histórico.",
    );
  });
});
