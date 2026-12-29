import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { AUDIO_POLL_MAX_MS, POLL_INTERVAL_MS } from "@/features/enrichment/polling";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { TermDetail } from "./TermDetail";
import {
  audioRef,
  enrichment,
  occurrence,
  OTHER_TERM_ID,
  sentence,
  TERM_ID,
  termDetail,
} from "./test-data";

type Detail = Parameters<typeof termDetail>[0];

function serveDetail(overrides: Detail) {
  let calls = 0;
  server.use(
    http.get("/api/v1/terms/{term_id}", ({ response }) => {
      calls += 1;
      return response(200).json(termDetail(overrides));
    }),
  );
  return () => calls;
}

/** Abre uma das abas do detalhe; o rótulo das três últimas leva a contagem. */
async function openTab(name: "Sentidos" | "Frases" | "Prática" | "Origem") {
  await userEvent.setup().click(await screen.findByRole("tab", { name: new RegExp(`^${name}`) }));
}

async function chooseAction(name: string) {
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "Ações do termo" }));
  await user.click(await screen.findByRole("menuitem", { name }));
}

const NOTICES = [
  "Não foi possível enriquecer este termo. Tente reprocessar.",
  /Não reconhecemos/,
  "Há contexto novo. Reprocessar substituirá suas edições.",
  /Corrigido de/,
  /Forma base:/,
  "Preparando este termo",
  "Reprocessando…",
];

function visibleNotices() {
  return NOTICES.filter((notice) => screen.queryByText(notice)).map(String);
}

const PATH = `/terms/${TERM_ID}`;

describe("TermDetail", () => {
  it("mostra texto, notas e ocorrências com fonte, timestamp e data", async () => {
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) =>
        response(200).json(
          termDetail({
            notes: "linha 1\nlinha 2",
            occurrences: [
              occurrence(1, {
                original_text: "Give up!",
                context_sentence: "Never give up.",
                source_url: "https://www.youtube.com/watch?v=abc",
                source_timestamp_seconds: 222,
              }),
              occurrence(2, { original_text: "giving up" }),
            ],
          }),
        ),
      ),
    );
    await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

    expect(await screen.findByRole("heading", { name: "give up" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Voltar para Termos" })).toHaveAttribute(
      "href",
      "/terms",
    );
    expect(screen.getByText(/linha 1/)).toHaveTextContent("linha 1 linha 2");
    const items = screen.getAllByRole("listitem");
    expect(items).toHaveLength(2);
    const [newest, oldest] = items;
    expect(newest).toHaveTextContent("Give up!");
    expect(oldest).toHaveTextContent("giving up");
    const first = within(screen.getByText("Give up!").closest("li") ?? document.body);
    expect(first.getByText("Never give up.")).toBeInTheDocument();
    const source = first.getByRole("link", { name: "https://www.youtube.com/watch?v=abc" });
    expect(source).toHaveAttribute("target", "_blank");
    expect(source).toHaveAttribute("rel", "noopener noreferrer");
    expect(first.getByText("em 3:42")).toBeInTheDocument();
    expect(first.getByText(/Capturado em 05\/03\/2026/)).toBeInTheDocument();
  });

  it("mostra termo sem ocorrências", async () => {
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) => response(200).json(termDetail())),
    );
    await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

    expect(await screen.findByText("Nenhuma ocorrência.")).toBeInTheDocument();
  });

  it("mostra 'Termo não encontrado.' com link para a lista no 404", async () => {
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) =>
        response(404).json({ detail: { code: "term_not_found" } }),
      ),
    );
    await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

    expect(await screen.findByText("Termo não encontrado.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Voltar para a lista" })).toHaveAttribute(
      "href",
      "/terms",
    );
  });

  it("mostra erro com nova tentativa quando a carga falha", async () => {
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) =>
        response.untyped(HttpResponse.json({ detail: "boom" }, { status: 500 })),
      ),
    );
    await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar o termo");
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument();
  });

  it("exclui o termo após confirmar o aviso de perda e volta para a lista", async () => {
    let deleted = false;
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) =>
        response(200).json(termDetail({ occurrences: [occurrence(1), occurrence(2)] })),
      ),
      http.delete("/api/v1/terms/{term_id}", ({ params, response }) => {
        deleted = params.term_id === TERM_ID;
        return response(204).empty();
      }),
    );
    const { router } = await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
    const user = userEvent.setup();

    await chooseAction("Excluir termo");
    const dialog = await screen.findByRole("alertdialog");
    expect(dialog).toHaveTextContent("Excluir este termo?");
    expect(dialog).toHaveTextContent(
      "As frases, os áudios e o progresso dele serão apagados e não dá para desfazer. Sua ofensiva não muda.",
    );
    expect(deleted).toBe(false);
    await user.click(within(dialog).getByRole("button", { name: "Excluir" }));

    await vi.waitFor(() => {
      expect(router.state.location.pathname).toBe("/terms");
    });
    expect(deleted).toBe(true);
    expect(await screen.findByText("Termo excluído.")).toBeInTheDocument();
  });

  it("cancelar a confirmação não exclui o termo", async () => {
    let deleted = false;
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) =>
        response(200).json(termDetail({ occurrences: [occurrence(1)] })),
      ),
      http.delete("/api/v1/terms/{term_id}", ({ response }) => {
        deleted = true;
        return response(204).empty();
      }),
    );
    await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
    const user = userEvent.setup();

    await chooseAction("Excluir termo");
    const dialog = await screen.findByRole("alertdialog");
    await user.click(within(dialog).getByRole("button", { name: "Cancelar" }));

    await vi.waitFor(() => {
      expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    });
    expect(deleted).toBe(false);
  });

  it("abre o formulário de edição no lugar e volta ao salvar", async () => {
    let current = termDetail({ notes: "antiga" });
    server.use(
      http.get("/api/v1/terms/{term_id}", ({ response }) => response(200).json(current)),
      http.patch("/api/v1/terms/{term_id}", ({ response }) => {
        current = termDetail({ text: "Give up", notes: "nova" });
        return response(200).json(current);
      }),
    );
    await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
    const user = userEvent.setup();

    await chooseAction("Editar termo");
    const term = screen.getByLabelText("Termo");
    await user.clear(term);
    await user.type(term, "Give up");
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    expect(await screen.findByRole("heading", { name: "Give up" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Termo")).not.toBeInTheDocument();
    expect(await screen.findByText("Termo atualizado.")).toBeInTheDocument();
  });

  describe("enriquecimento", () => {
    it("termo ready mostra enriquecimento, frases e o sentido de cada ocorrência", async () => {
      serveDetail({
        enrichment: enrichment(),
        sentences: [sentence(1, { text: "She gave up smoking." })],
        occurrences: [
          occurrence(1, { context_sentence: "Never give up.", sense_index: 1 }),
          occurrence(2, { original_text: "giving up" }),
        ],
      });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      expect(await screen.findByText("/ɡɪv ˈʌp/")).toBeInTheDocument();
      expect(screen.getByText("to stop trying to do something")).toBeInTheDocument();
      expect(screen.getAllByRole("tab").map((tab) => tab.textContent)).toEqual([
        "Sentidos",
        "Frases · 1",
        "Prática · 0",
        "Origem · 2",
      ]);
      await openTab("Frases");
      const sentences = within(screen.getByRole("tabpanel"));
      expect(sentences.getByText("She gave up smoking.")).toBeInTheDocument();
      expect(sentences.getByText("Frase 1.")).toBeInTheDocument();
      expect(sentences.queryByText("Never give up.")).not.toBeInTheDocument();
      await openTab("Origem");
      expect(within(screen.getByRole("tabpanel")).getByText("Never give up.")).toBeInTheDocument();
      expect(screen.getByText("Sentido 2: to stop a habit")).toBeInTheDocument();
      const origin = within(screen.getByRole("tabpanel"));
      const plain = within(origin.getByText("giving up").closest("li") ?? document.body);
      expect(plain.queryByText(/^Sentido/)).not.toBeInTheDocument();
      expect(visibleNotices()).toEqual([]);
    });

    it.each<[string, Detail, string[]]>([
      ["pendente sem enriquecimento", { status: "pending" }, ["Preparando este termo"]],
      [
        "reprocessando com enriquecimento anterior",
        { status: "enriching", enrichment: enrichment() },
        ["Reprocessando…"],
      ],
      [
        "falha com enriquecimento anterior",
        { status: "failed", enrichment: enrichment() },
        ["Não foi possível enriquecer este termo. Tente reprocessar."],
      ],
      ["não reconhecido", { text: "asdf", status: "unrecognized" }, [String(NOTICES[1])]],
      [
        "contexto novo em termo editado",
        { enrichment: enrichment({ edited_by_user: true }), new_context_pending: true },
        ["Há contexto novo. Reprocessar substituirá suas edições."],
      ],
      [
        "grafia corrigida",
        { text: "receive", spelling_corrected_from: "recieve", enrichment: enrichment() },
        [String(NOTICES[3])],
      ],
      [
        "texto confirmado diferente do lema",
        { text: "gave up", text_confirmed: true, enrichment: enrichment() },
        [String(NOTICES[4])],
      ],
      [
        "texto confirmado igual ao lema",
        { text: "Give Up", text_confirmed: true, enrichment: enrichment() },
        [],
      ],
    ])("%s", async (_, overrides, expected) => {
      serveDetail(overrides);
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
      await screen.findByRole("heading", { level: 1 });

      expect(visibleNotices()).toEqual(expected);
    });

    it("mostra os textos dos avisos com o termo", async () => {
      serveDetail({
        text: "receive",
        spelling_corrected_from: "recieve",
        text_confirmed: true,
        enrichment: enrichment({ canonical_form: "receipt" }),
      });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      expect(await screen.findByText(/Corrigido de/)).toHaveTextContent("Corrigido de recieve");
      expect(screen.getByText(/Forma base:/)).toHaveTextContent("Forma base: receipt");
    });

    it.each<["en" | "ko", string]>([
      ["en", "inglês"],
      ["ko", "coreano"],
    ])("não reconhecido cita o texto e o idioma do termo (%s)", async (language, name) => {
      serveDetail({ text: "asdf", status: "unrecognized", language });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      expect(
        await screen.findByRole("heading", { name: `Não reconhecemos “asdf” em ${name}` }),
      ).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Excluir termo" })).toBeInTheDocument();
      expect(screen.queryByRole("tab")).not.toBeInTheDocument();
    });

    it("não reconhecido: 'Corrigir o texto' abre a edição", async () => {
      serveDetail({ text: "asdf", status: "unrecognized" });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      await userEvent
        .setup()
        .click(await screen.findByRole("button", { name: "Corrigir o texto" }));

      expect(screen.getByLabelText("Termo")).toHaveValue("asdf");
    });

    it("fusão pendente aparece também no termo em preparo", async () => {
      serveDetail({
        status: "pending",
        merge_proposal: { id: OTHER_TERM_ID, text: "give up", target_edited: false },
      });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      expect(await screen.findByText(/Fundir os dois\?/)).toBeInTheDocument();
    });

    it("em preparo mostra a frase de contexto e os blocos que vêm depois", async () => {
      serveDetail({
        status: "pending",
        occurrences: [occurrence(1, { context_sentence: "Never give up." })],
      });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      expect(await screen.findByRole("heading", { name: "Onde você viu" })).toBeInTheDocument();
      expect(screen.getByText("give up", { selector: "mark" })).toBeInTheDocument();
      for (const name of ["Tradução", "Definição", "Frases de exemplo"]) {
        expect(screen.getByRole("region", { name: `${name}: em preparo` })).toBeInTheDocument();
      }
      expect(screen.queryByRole("tab")).not.toBeInTheDocument();
      // A frase já está em "Onde você viu": a ocorrência não a repete.
      expect(screen.queryByRole("heading", { name: "Ocorrências" })).not.toBeInTheDocument();
    });

    it("em preparo, a ocorrência com link continua visível", async () => {
      serveDetail({
        status: "pending",
        occurrences: [
          occurrence(1, {
            context_sentence: "Never give up.",
            source_url: "https://example.com/ep1",
          }),
        ],
      });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      expect(
        await screen.findByRole("link", { name: "https://example.com/ep1" }),
      ).toBeInTheDocument();
    });

    it("falhou: oferece reprocessar e mostra as notas sem abas", async () => {
      serveDetail({ status: "failed", notes: "vi numa série" });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      expect(await screen.findByRole("button", { name: "Reprocessar" })).toBeInTheDocument();
      expect(screen.getByText("vi numa série")).toBeInTheDocument();
      expect(screen.queryByRole("tab")).not.toBeInTheDocument();
    });

    it.each(["pending", "unrecognized"] as const)(
      "sem enriquecimento (%s), notas, ocorrências e prática continuam acessíveis",
      async (status) => {
        serveDetail({
          status,
          notes: "vi numa série",
          occurrences: [
            occurrence(1, { context_sentence: "Never give up." }),
            occurrence(2, {
              context_sentence: "Do not give up now.",
              source_url: "https://example.com/ep1",
            }),
          ],
          practice_rounds: [
            {
              round_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb01",
              created_at: "2026-12-09T12:00:00Z",
              last_text: "I gave up on the project.",
              verdict: "good",
            },
          ],
        });
        await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

        const origin = within(
          (await screen.findByRole("heading", { name: "Ocorrências" })).closest("section") ??
            document.body,
        );
        expect(screen.getByText("vi numa série")).toBeInTheDocument();
        expect(origin.getByText("Do not give up now.")).toBeInTheDocument();
        expect(origin.getByRole("link", { name: "https://example.com/ep1" })).toBeInTheDocument();
        expect(origin.getAllByRole("button", { name: /Editar/ })).toHaveLength(2);
        expect(origin.getAllByRole("button", { name: /Excluir/ })).toHaveLength(2);
        expect(screen.getByText("I gave up on the project.")).toBeInTheDocument();
      },
    );

    it.each([
      ["daily_limit", "Você atingiu o limite diário de uso da IA", /a partir de amanhã/, 1],
      ["paused", "A IA está em pausa por enquanto", /quando a IA voltar/, 0],
    ] as const)("na fila com o bloqueio %s", async (ai_block, title, text, links) => {
      serveDetail({ status: "pending", ai_block });
      const { container } = await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      expect(await screen.findByText(title)).toBeInTheDocument();
      expect(screen.getByText(text)).toBeInTheDocument();
      expect(screen.queryByText("Preparando este termo")).not.toBeInTheDocument();
      expect(screen.queryAllByRole("link", { name: "Ver uso" })).toHaveLength(links);
      const placeholders = container.querySelectorAll("[data-slot=skeleton]");
      expect(placeholders).toHaveLength(7);
      for (const placeholder of placeholders) expect(placeholder).toHaveClass("animate-none");
    });

    it("reprocessando mantém o conteúdo anterior", async () => {
      serveDetail({ status: "enriching", enrichment: enrichment() });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      expect(await screen.findByText("to stop trying to do something")).toBeInTheDocument();
      expect(screen.queryByText("Preparando este termo")).not.toBeInTheDocument();
    });

    it("menu: editar, reprocessar, suspender e excluir", async () => {
      serveDetail({
        enrichment: enrichment(),
        review: {
          card_id: "11111111-1111-4111-8111-111111111111",
          version: 2,
          mastery: "review",
          strength: 3,
          suspended: false,
          lapses: 0,
          due_in_days: 4,
        },
      });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      await userEvent.setup().click(await screen.findByRole("button", { name: "Ações do termo" }));

      const items = await screen.findAllByRole("menuitem");
      expect(items.map((item) => item.textContent)).toEqual([
        "Editar termo",
        "Reprocessar",
        "Suspender",
        "Excluir termo",
      ]);
    });

    it("menu: reprocessar termo com edições confirma antes", async () => {
      serveDetail({ enrichment: enrichment({ edited_by_user: true }) });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      await chooseAction("Reprocessar");

      expect(await screen.findByRole("alertdialog")).toHaveTextContent(
        "Reprocessar substituirá suas edições em give up. Continuar?",
      );
    });

    it("manter separados faz o banner de fusão sumir", async () => {
      let current = termDetail({
        text: "gave up",
        enrichment: enrichment(),
        merge_proposal: { id: OTHER_TERM_ID, text: "give up", target_edited: false },
      });
      server.use(
        http.get("/api/v1/terms/{term_id}", ({ response }) => response(200).json(current)),
        http.post("/api/v1/terms/{term_id}/merge/dismiss", ({ response }) => {
          current = { ...current, merge_proposal: null, text_confirmed: true };
          return response(200).json(current);
        }),
      );
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      await userEvent
        .setup()
        .click(await screen.findByRole("button", { name: "Manter separados" }));

      await vi.waitFor(() => {
        expect(screen.queryByText(/Fundir os dois\?/)).not.toBeInTheDocument();
      });
      expect(screen.getByText(/Forma base:/)).toHaveTextContent("Forma base: give up");
      expect(screen.queryByText("Fusão pendente")).not.toBeInTheDocument();
    });

    it("edita o enriquecimento no lugar e volta à visualização ao salvar", async () => {
      let current = termDetail({ enrichment: enrichment() });
      server.use(
        http.get("/api/v1/terms/{term_id}", ({ response }) => response(200).json(current)),
        http.patch("/api/v1/terms/{term_id}/enrichment", ({ response }) => {
          current = termDetail({
            enrichment: enrichment({
              edited_by_user: true,
              payload: { ...enrichment().payload, pronunciation: "/novo/" },
            }),
          });
          return response(200).json(current);
        }),
      );
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
      const user = userEvent.setup();

      await user.click(await screen.findByRole("button", { name: "Editar enriquecimento" }));
      const ipa = screen.getByLabelText("Pronúncia (IPA)");
      await user.clear(ipa);
      await user.type(ipa, "/novo/");
      await user.click(screen.getByRole("button", { name: "Salvar" }));

      expect(await screen.findByText("/novo/")).toBeInTheDocument();
      expect(screen.queryByLabelText("IPA")).not.toBeInTheDocument();
    });

    describe("atualização automática", () => {
      beforeEach(() => {
        vi.useFakeTimers({ shouldAdvanceTime: true });
      });
      afterEach(() => {
        vi.useRealTimers();
      });

      it("recarrega a cada 3 s enquanto o termo está na fila", async () => {
        const calls = serveDetail({ status: "enriching" });
        await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
        await screen.findByText("Preparando este termo");

        await act(() => vi.advanceTimersByTimeAsync(3000));

        await vi.waitFor(() => {
          expect(calls()).toBeGreaterThanOrEqual(2);
        });
      });

      it("não recarrega termo pronto", async () => {
        const calls = serveDetail({ enrichment: enrichment() });
        await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
        await screen.findByText("/ɡɪv ˈʌp/");

        await act(() => vi.advanceTimersByTimeAsync(6000));

        expect(calls()).toBe(1);
      });
    });
  });

  describe("bloco Revisão", () => {
    const REVIEW = {
      card_id: "11111111-1111-4111-8111-111111111111",
      version: 2,
      mastery: "review" as const,
      strength: 3,
      suspended: false,
      lapses: 2,
      due_in_days: 4,
    };

    it("termo sem cartão não mostra o bloco", async () => {
      serveDetail({});
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      await screen.findByRole("heading", { level: 1 });
      expect(screen.queryByRole("heading", { name: "Revisão" })).not.toBeInTheDocument();
    });

    async function reviewBlock() {
      const section = (await screen.findByRole("heading", { name: "Revisão" })).closest("section");
      if (!section) throw new Error("bloco Revisão ausente");
      return within(section);
    }

    it("mostra rótulo, barras, próxima revisão e, ao toque, os lapsos", async () => {
      serveDetail({ review: REVIEW });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      const block = await reviewBlock();
      expect(block.getByText("Em revisão")).toBeInTheDocument();
      expect(block.getByRole("img", { name: "Força 3 de 5" })).toBeInTheDocument();
      expect(block.getByText("· próxima em 4 dias")).toBeInTheDocument();
      await userEvent.setup().click(block.getByRole("button"));
      expect(block.getByText("2")).toBeInTheDocument();
    });

    it.each([
      ["learning", "Aprendendo"],
      ["mastered", "Dominado"],
      ["leech", "Problemático"],
    ] as const)("domínio %s mostra %s", async (mastery, label) => {
      serveDetail({ review: { ...REVIEW, mastery } });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      expect((await reviewBlock()).getByText(label)).toBeInTheDocument();
    });

    it("cartão novo: Ainda não revisado", async () => {
      serveDetail({ review: { ...REVIEW, mastery: "new", strength: 0, due_in_days: null } });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      expect(await screen.findByText("· Ainda não revisado")).toBeInTheDocument();
      expect(screen.getByText("Novo")).toBeInTheDocument();
    });

    it("suspende e reativa pelo PATCH", async () => {
      serveDetail({ review: REVIEW });
      const sent: boolean[] = [];
      server.use(
        http.patch("/api/v1/cards/{card_id}", async ({ request, response }) => {
          const body = await request.json();
          sent.push(body.suspended);
          return response(200).json({ ...REVIEW, suspended: body.suspended, version: 3 });
        }),
      );
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      await chooseAction("Suspender");
      const block = await reviewBlock();
      expect(await block.findByText("Suspenso")).toBeInTheDocument();
      expect(block.queryByText("Em revisão")).not.toBeInTheDocument();

      await chooseAction("Reativar");
      expect(await block.findByText("Em revisão")).toBeInTheDocument();
      expect(sent).toEqual([true, false]);
    });
  });

  describe("áudio", () => {
    const WITH_AUDIO: Detail = {
      enrichment: enrichment(),
      audio: audioRef(1),
      sentences: [
        sentence(1, { text: "She gave up smoking.", audio: audioRef(2) }),
        sentence(2, { text: "I won't give up.", origin: "user_written", audio: audioRef(3) }),
      ],
      occurrences: [
        occurrence(1, { context_sentence: "Never give up.", context_audio: audioRef(4) }),
      ],
    };

    function audioButtons() {
      return screen
        .queryAllByRole("button", { name: /^Ouvir/ })
        .map((button) => button.getAttribute("aria-label"));
    }

    it("com enriquecimento: termo sem tartaruga; frases com os dois botões", async () => {
      serveDetail(WITH_AUDIO);
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
      await screen.findByRole("tab", { name: "Sentidos" });

      // Cabeçalho e exemplo do primeiro sentido.
      expect(audioButtons()).toEqual(["Ouvir: give up", "Ouvir: She gave up smoking."]);
      await openTab("Frases");
      expect(audioButtons()).toEqual([
        "Ouvir: give up",
        "Ouvir: She gave up smoking.",
        "Ouvir devagar: She gave up smoking.",
        "Ouvir: I won't give up.",
        "Ouvir devagar: I won't give up.",
      ]);
      await openTab("Origem");
      expect(audioButtons()).toEqual([
        "Ouvir: give up",
        "Ouvir: Never give up.",
        "Ouvir devagar: Never give up.",
      ]);
    });

    it("sem enriquecimento não mostra botões", async () => {
      serveDetail({
        status: "failed",
        occurrences: [occurrence(1, { context_sentence: "Never give up." })],
      });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
      await screen.findByText("Never give up.");

      expect(audioButtons()).toEqual([]);
    });

    it("áudio que falhou oferece 'Gerar áudio de novo', que chama o retry e recarrega", async () => {
      const failed = audioRef(1, "failed");
      let retried = false;
      const retries: string[] = [];
      server.use(
        http.get("/api/v1/terms/{term_id}", ({ response }) =>
          response(200).json(
            termDetail({
              enrichment: enrichment(),
              audio: retried ? audioRef(1, "generating") : failed,
            }),
          ),
        ),
        http.post("/api/v1/audio/{clip_id}/retry", ({ params, response }) => {
          retries.push(params.clip_id);
          retried = true;
          return response(200).json({ status: "generating", clip_id: params.clip_id });
        }),
      );
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      const term = await screen.findByRole("button", { name: "Ouvir: give up" });
      expect(term).toHaveAttribute("aria-disabled", "true");
      expect(term).toHaveAccessibleDescription("Não foi possível gerar o áudio");
      await userEvent.setup().click(screen.getByRole("button", { name: "Gerar áudio de novo" }));

      await vi.waitFor(() => {
        expect(screen.queryByRole("button", { name: "Gerar áudio de novo" })).toBeNull();
      });
      expect(retries).toEqual([failed.clip_id]);
      expect(screen.getByRole("button", { name: "Ouvir: give up" })).toHaveAccessibleDescription(
        "Áudio sendo gerado",
      );
    });

    it("retry com o limite diário atingido mostra a mensagem", async () => {
      serveDetail({ enrichment: enrichment(), audio: audioRef(1, "failed") });
      server.use(
        http.post("/api/v1/audio/{clip_id}/retry", ({ response }) =>
          response(409).json({
            detail: { code: "daily_limit_reached" },
          }),
        ),
      );
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      await userEvent
        .setup()
        .click(await screen.findByRole("button", { name: "Gerar áudio de novo" }));

      expect(
        await screen.findByText("Você atingiu o limite diário de uso da IA"),
      ).toBeInTheDocument();
      expect(screen.getByText("Tente de novo amanhã.")).toBeInTheDocument();
      expect(screen.queryByText(/US\$/)).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Gerar áudio de novo" })).toBeInTheDocument();
    });

    describe("atualização automática", () => {
      beforeEach(() => {
        vi.useFakeTimers({ shouldAdvanceTime: true });
      });
      afterEach(() => {
        vi.useRealTimers();
      });

      it("recarrega enquanto há áudio sendo gerado e para quando fica pronto", async () => {
        let calls = 0;
        server.use(
          http.get("/api/v1/terms/{term_id}", ({ response }) => {
            calls += 1;
            const status = calls < 2 ? "generating" : "ready";
            return response(200).json(
              termDetail({
                enrichment: enrichment(),
                audio: audioRef(1),
                sentences: [sentence(1, { audio: audioRef(2, status) })],
              }),
            );
          }),
        );
        await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
        await openTab("Frases");
        const button = screen.getByRole("button", { name: "Ouvir: Sentence 1." });
        expect(button).toHaveAttribute("aria-disabled", "true");

        await act(() => vi.advanceTimersByTimeAsync(3000));
        await vi.waitFor(() => {
          expect(screen.getByRole("button", { name: "Ouvir: Sentence 1." })).not.toHaveAttribute(
            "aria-disabled",
          );
        });

        await act(() => vi.advanceTimersByTimeAsync(9000));
        expect(calls).toBe(2);
      });

      it("para de recarregar quando os áudios ficam parados em 'gerando' por 2 min", async () => {
        const calls = serveDetail({
          enrichment: enrichment(),
          audio: audioRef(1, "generating"),
        });
        await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
        await screen.findByRole("button", { name: "Ouvir: give up" });

        await act(() => vi.advanceTimersByTimeAsync(AUDIO_POLL_MAX_MS + POLL_INTERVAL_MS));
        const stopped = calls();
        await act(() => vi.advanceTimersByTimeAsync(10 * POLL_INTERVAL_MS));

        expect(stopped).toBeGreaterThan(30);
        expect(calls()).toBe(stopped);
      });

      it("editar a frase própria mostra o áudio novo 'gerando' e volta a recarregar", async () => {
        let edited = false;
        let calls = 0;
        const own = (text: string, audio: ReturnType<typeof audioRef> | null) =>
          sentence(2, { text, origin: "user_written", translation_pt: null, audio });
        server.use(
          http.get("/api/v1/terms/{term_id}", ({ response }) => {
            calls += 1;
            return response(200).json(
              termDetail({
                enrichment: enrichment(),
                audio: audioRef(1),
                sentences: [
                  edited
                    ? own("I will never give up.", { status: "generating", clip_id: null })
                    : own("I won't give up.", audioRef(3)),
                ],
              }),
            );
          }),
          http.patch("/api/v1/terms/{term_id}/sentences/{sentence_id}", ({ response }) => {
            edited = true;
            return response(200).json(own("I will never give up.", null));
          }),
        );
        await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
        const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });

        await user.click(await screen.findByRole("tab", { name: /^Frases/ }));
        expect(screen.getByRole("button", { name: "Ouvir: I won't give up." })).not.toHaveAttribute(
          "aria-disabled",
        );
        await user.click(screen.getByRole("button", { name: "Editar frase: I won't give up." }));
        const field = screen.getByLabelText("Frase");
        await user.clear(field);
        await user.type(field, "I will never give up.");
        await user.click(screen.getByRole("button", { name: "Salvar" }));

        const button = await screen.findByRole("button", {
          name: "Ouvir: I will never give up.",
        });
        expect(button).toHaveAttribute("aria-disabled", "true");
        expect(button).toHaveAccessibleDescription("Áudio sendo gerado");
        expect(screen.queryByRole("button", { name: "Ouvir: I won't give up." })).toBeNull();

        const before = calls;
        await act(() => vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS));
        expect(calls).toBeGreaterThan(before);
      });
    });
  });
  describe("frases da prática (RF-016)", () => {
    const ROUND = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb01";

    it("lista as rodadas com texto, marca do termo e link para a rodada", async () => {
      serveDetail({
        enrichment: enrichment(),
        practice_rounds: [
          {
            round_id: ROUND,
            created_at: "2026-12-09T12:00:00Z",
            last_text: "I gave up on the project.",
            verdict: "good",
          },
          {
            round_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb02",
            created_at: "2026-12-08T12:00:00Z",
            last_text: "I give up yesterday.",
            verdict: "wrong",
          },
        ],
      });
      const { router } = await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });
      const user = userEvent.setup();

      await openTab("Prática");
      const heading = screen.getByRole("heading", { name: "Frases que você escreveu" });
      const section = heading.closest("section") ?? document.body;
      const [first, second, ...rest] = within(section).getAllByRole("link");
      if (first === undefined || second === undefined) throw new Error("faltam rodadas");
      expect(rest).toHaveLength(0);
      expect(first).toHaveTextContent("I gave up on the project.");
      expect(within(first).getByText("Bem usado")).toBeInTheDocument();
      expect(within(second).getByText("Errado ou ausente")).toBeInTheDocument();

      await user.click(first);
      expect(router.state.location.pathname).toBe(`/practice/rounds/${ROUND}`);
    });

    it("sem rodadas, a seção não aparece", async () => {
      serveDetail({ practice_rounds: [] });
      await renderWithRouter(<TermDetail termId={TERM_ID} />, { path: PATH });

      await screen.findByRole("heading", { name: "Ocorrências" });
      expect(screen.queryByText("Frases que você escreveu")).not.toBeInTheDocument();
    });
  });
});
