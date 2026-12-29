import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { enrichment, occurrence, payload, sentence, TERM_ID, termDetail } from "./test-data";
import { TermPreview } from "./TermPreview";

type Detail = ReturnType<typeof termDetail>;

function serveDetail(overrides: Partial<Detail> = {}) {
  const requests: string[] = [];
  server.use(
    http.get("/api/v1/terms/{term_id}", ({ request, response }) => {
      requests.push(request.url);
      return response(200).json(termDetail(overrides));
    }),
  );
  return requests;
}

async function renderPreview(overrides: Partial<Detail> = {}) {
  const requests = serveDetail(overrides);
  const result = await renderWithRouter(<TermPreview termId={TERM_ID} />);
  await screen.findByRole("heading", { level: 2 });
  return { ...result, requests };
}

const marks = (container: HTMLElement) =>
  [...container.querySelectorAll("mark")].map((mark) => mark.textContent);

describe("TermPreview", () => {
  it("prefere a frase de contexto ao exemplo gerado", async () => {
    const { container } = await renderPreview({
      occurrences: [occurrence(1), occurrence(2, { context_sentence: "Never give up on this." })],
      sentences: [sentence(1, { text: "I will not give up." })],
    });

    expect(container.querySelector("p.italic")).toHaveTextContent("Never give up on this.");
    expect(screen.queryByText(/I will not/)).not.toBeInTheDocument();
  });

  it("sem contexto, usa o primeiro exemplo", async () => {
    const { container } = await renderPreview({
      occurrences: [occurrence(1)],
      sentences: [sentence(1, { text: "I will not give up." }), sentence(2)],
    });

    expect(marks(container)).toEqual(["give up"]);
    expect(screen.queryByText("Sentence 2.")).not.toBeInTheDocument();
  });

  it.each([
    ["não marca dentro de outra palavra", "ring", [], "They bring a Ring.", ["Ring"]],
    ["marca a flexão", "give up", ["gave up"], "She gave up early.", ["gave up"]],
    ["trata o termo como texto, não como regex", "why (not)?", [], "So why (not)?", ["why (not)?"]],
    ["marca o coreano com partícula colada", "학교", [], "저는 학교에 가요.", ["학교"]],
    ["sem o termo na frase, não marca nada", "ring", [], "They bring it.", []],
  ])("no exemplo, %s", async (_case, text, inflections, example, expected) => {
    const { container } = await renderPreview({
      text,
      enrichment: enrichment({ payload: payload({ canonical_form: text, inflections }) }),
      sentences: [sentence(1, { text: example })],
    });

    expect(marks(container)).toEqual(expected);
    expect(container.querySelector("p.italic")).toHaveTextContent(example);
  });

  it.each([
    ["atrasado", { due_in_days: -2 }, "Em revisão · atrasado há 2 dias"],
    ["próxima", { due_in_days: 15 }, "Em revisão · próxima em 15 dias"],
    ["suspenso", { due_in_days: 15, suspended: true }, "Suspenso"],
    ["sem data", { due_in_days: null }, "Em revisão"],
  ])("resume a revisão: %s", async (_case, overrides, expected) => {
    await renderPreview({
      review: { mastery: "review", strength: 3, suspended: false, ...overrides } as NonNullable<
        Detail["review"]
      >,
    });

    const line = screen.getByRole("img", { name: /Força/ }).parentElement?.querySelector("p");
    expect(line?.textContent).toBe(expected);
  });

  it.each([
    ["failed", "Não foi possível preparar."],
    ["unrecognized", "Não reconhecido. Confira a grafia."],
    ["pending", "Na fila. Fica pronto em instantes."],
    ["enriching", "Preparando… Fica pronto em instantes."],
  ] as const)("explica a situação %s", async (status, message) => {
    await renderPreview({ status });

    expect(screen.getByText(message)).toBeInTheDocument();
  });

  it.each([
    ["daily_limit", "Na fila. Fica pronto a partir de amanhã."],
    ["paused", "Na fila. Fica pronto quando a IA voltar."],
  ] as const)(
    "na fila com o bloqueio %s, não promete o termo em instantes",
    async (block, text) => {
      serveDetail({ status: "pending" });
      await renderWithRouter(<TermPreview termId={TERM_ID} block={block} />);

      expect(await screen.findByText(text)).toBeInTheDocument();
    },
  );

  describe("atualização automática", () => {
    beforeEach(() => {
      vi.useFakeTimers({ shouldAdvanceTime: true });
    });
    afterEach(() => {
      vi.useRealTimers();
    });

    it("refaz a consulta a cada 3 s enquanto o termo está em preparo", async () => {
      const { requests } = await renderPreview({ status: "pending" });

      await act(() => vi.advanceTimersByTimeAsync(3000));

      await vi.waitFor(() => {
        expect(requests.length).toBeGreaterThanOrEqual(2);
      });
    });

    it("não refaz a consulta com o termo pronto", async () => {
      const { requests } = await renderPreview();

      await act(() => vi.advanceTimersByTimeAsync(6000));

      expect(requests).toHaveLength(1);
    });
  });

  it("no erro, permite tentar de novo e mantém o link para o termo", async () => {
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) =>
        response.untyped(new Response(null, { status: 500 })),
      ),
    );
    await renderWithRouter(<TermPreview termId={TERM_ID} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar o termo");
    expect(screen.getByRole("link", { name: "Abrir termo completo" })).toHaveAttribute(
      "href",
      `/terms/${TERM_ID}`,
    );
    serveDetail();
    await userEvent.setup().click(screen.getByRole("button", { name: "Tentar de novo" }));
    expect(await screen.findByRole("heading", { name: "give up" })).toBeInTheDocument();
  });
});
