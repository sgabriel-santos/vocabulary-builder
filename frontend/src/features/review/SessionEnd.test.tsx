import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { progressQueryOptions } from "@/features/progress/queries";
import { emptyProgress, http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { ReviewSession } from "./ReviewSession";
import { reviewCard, session } from "./test-data";

type Body = ReturnType<typeof session>;

function serve(body: Body) {
  server.use(http.get("/api/v1/review/session", ({ response }) => response(200).json(body)));
}

async function open() {
  return renderWithRouter(<ReviewSession extend={false} />, { path: "/review" });
}

/** O resumo só aparece depois de uma nota nesta visita. */
async function finish(
  overrides: Parameters<typeof session>[1],
  cachedProgress?: ReturnType<typeof emptyProgress>,
) {
  serve(session(reviewCard()));
  server.use(
    http.post("/api/v1/cards/{card_id}/reviews", ({ response }) =>
      response.untyped(
        HttpResponse.json({
          review_id: "55555555-5555-4555-8555-555555555555",
          session: session(null, overrides),
        }),
      ),
    ),
  );
  const { queryClient } = await open();
  if (cachedProgress) {
    // Como em produção: o Início acabou de carregar a ofensiva, ainda dentro do staleTime.
    queryClient.setDefaultOptions({ queries: { retry: false, staleTime: 30_000 } });
    queryClient.setQueryData(progressQueryOptions().queryKey, cachedProgress);
  }
  await screen.findByRole("group", { name: "Ações do cartão" });
  const user = userEvent.setup();
  await user.keyboard(" ");
  await user.keyboard("3");
}

const DONE = {
  done_reviews: 12,
  done_new: 2,
  answers_today: 6,
  correct_today: 5,
  tomorrow_reviews: 7,
  tomorrow_new: 2,
  has_any_card: true,
  goal: { done: 14, total: 14, remaining: 0, beyond: 0 },
};

function serveStreak() {
  server.use(
    http.get("/api/v1/progress", ({ response }) =>
      response(200).json({ ...emptyProgress(), situation: "studied_today", current_streak: 12 }),
    ),
  );
}

describe("fim da sessão", () => {
  it("mostra ofensiva, cartões, acertos arredondados e a previsão", async () => {
    serveStreak();
    await finish(DONE);

    expect(
      await screen.findByRole("heading", { name: "12 dias de ofensiva!" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Sessão concluída: 14 cartões hoje. Até amanhã.")).toBeInTheDocument();
    expect(screen.getByText("83%")).toBeInTheDocument();
    expect(screen.getByText("Meta de hoje batida")).toBeInTheDocument();
    expect(screen.getByText("14 de 14 cartões · amanhã: ~9")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Voltar ao início" })).toHaveAttribute("href", "/");
    expect(screen.queryByRole("link", { name: /Continuar revisando/ })).not.toBeInTheDocument();
  });

  it("arredonda a porcentagem sem erro de ponto flutuante", async () => {
    await finish({ ...DONE, answers_today: 40, correct_today: 23 });

    expect(await screen.findByText("58%")).toBeInTheDocument();
  });

  it("não mostra a ofensiva de antes da nota enquanto a nova carrega", async () => {
    let release: () => void = () => undefined;
    const released = new Promise<void>((resolve) => {
      release = resolve;
    });
    server.use(
      http.get("/api/v1/progress", async ({ response }) => {
        await released;
        return response(200).json({ ...emptyProgress(), current_streak: 12 });
      }),
    );
    await finish(DONE, { ...emptyProgress(), current_streak: 11 });

    expect(await screen.findByText("Meta de hoje batida")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /ofensiva/ })).not.toBeInTheDocument();
    release();
    expect(
      await screen.findByRole("heading", { name: "12 dias de ofensiva!" }),
    ).toBeInTheDocument();
  });

  it("se a nova consulta falhar, não mostra a ofensiva antiga", async () => {
    server.use(
      http.get("/api/v1/progress", ({ response }) =>
        response.untyped(HttpResponse.json({}, { status: 500 })),
      ),
    );
    await finish(DONE, { ...emptyProgress(), current_streak: 11 });

    expect(await screen.findByRole("heading", { name: "Sessão concluída" })).toBeInTheDocument();
  });

  it("sem respostas não mostra a porcentagem", async () => {
    await finish({ ...DONE, answers_today: 0, correct_today: 0 });

    expect(await screen.findByRole("link", { name: "Voltar ao início" })).toBeInTheDocument();
    expect(screen.queryByText("acertos")).not.toBeInTheDocument();
  });

  it("falha do progresso não derruba o resumo", async () => {
    server.use(
      http.get("/api/v1/progress", ({ response }) =>
        response.untyped(HttpResponse.json({}, { status: 500 })),
      ),
    );
    await finish(DONE);

    expect(await screen.findByRole("heading", { name: "Sessão concluída" })).toBeInTheDocument();
    expect(screen.getByText("83%")).toBeInTheDocument();
  });
});

describe("Revisar sem cartão ao abrir", () => {
  it("sem nenhum cartão oferece captura e importação", async () => {
    serve(session(null, { has_any_card: false }));
    await open();

    expect(
      await screen.findByRole("heading", { name: "Nenhum cartão para revisar ainda" }),
    ).toBeInTheDocument();
    const page = within(screen.getByRole("main"));
    expect(page.getByRole("link", { name: "Adicionar termo" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Importar uma lista" })).toHaveAttribute(
      "href",
      "/import",
    );
  });

  it("tudo feito oferece a prática e a volta ao início", async () => {
    serve(session(null, DONE));
    await open();

    expect(await screen.findByRole("heading", { name: "Tudo em dia!" })).toBeInTheDocument();
    expect(
      screen.getByText("Você já fez os 14 cartões de hoje. Amanhã: cerca de 9 cartões."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Praticar com frases" })).toHaveAttribute(
      "href",
      "/practice",
    );
    expect(screen.getByRole("link", { name: "Voltar ao início" })).toBeInTheDocument();
  });

  it("limite atingido oferece continuar ou parar", async () => {
    serve(
      session(null, {
        has_any_card: true,
        goal: { done: 100, total: 100, remaining: 0, beyond: 18 },
      }),
    );
    await open();

    expect(
      await screen.findByRole("heading", { name: "Limite de hoje atingido" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Continuar revisando · 18" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Parar por hoje" })).toHaveAttribute("href", "/");
  });
});
