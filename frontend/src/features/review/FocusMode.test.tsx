import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { mockDesktop } from "@/test/viewport";

import { ReviewSession } from "./ReviewSession";
import {
  gapCard,
  listeningCard,
  multipleChoiceCard,
  recognitionCard,
  reviewCard,
  revealResponse,
  session,
} from "./test-data";

type Body = ReturnType<typeof session>;
type Goal = Body["summary"]["goal"];

function serve(body: Body) {
  server.use(http.get("/api/v1/review/session", ({ response }) => response(200).json(body)));
}

function withGoal(goal: Goal, card: Body["card"] = reviewCard()) {
  return session(card, { goal });
}

async function renderSession({ extend = false } = {}) {
  const result = await renderWithRouter(<ReviewSession extend={extend} />, { path: "/review" });
  await screen.findByRole("group", { name: "Ações do cartão" });
  return { ...result, user: userEvent.setup() };
}

function captureGrade() {
  const requests: unknown[] = [];
  server.use(
    http.post("/api/v1/cards/{card_id}/reviews", async ({ request, response }) => {
      requests.push(await request.json());
      return response.untyped(
        HttpResponse.json({
          review_id: "55555555-5555-4555-8555-555555555555",
          session: session(null),
        }),
      );
    }),
  );
  return requests;
}

const band = () => screen.getByRole("group", { name: "Ações do cartão" });
const nav = () => screen.queryByRole("navigation", { name: "Navegação principal" });

describe("revisão em modo foco", () => {
  it("não tem navegação e o botão de fechar leva ao Início", async () => {
    serve(session(reviewCard()));
    const { router, user } = await renderSession();

    expect(nav()).not.toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: "Encerrar revisão" }));

    expect(router.state.location.pathname).toBe("/");
  });

  it("mostra o progresso da meta", async () => {
    serve(withGoal({ done: 5, total: 12, remaining: 7, beyond: 0 }));
    await renderSession();

    const bar = screen.getByRole("progressbar", { name: "Progresso da meta" });
    expect(bar).toHaveAttribute("aria-valuetext", "5 de 12 cartões");
    expect(screen.getByText("5/12")).toBeInTheDocument();
  });

  it.each([
    { extend: true, beyond: 4, label: "Extras · 4 restantes" },
    { extend: false, beyond: 1, label: "Extras · 1 restante" },
    // Novo liberado pela D6: não entra na contagem.
    { extend: false, beyond: 0, label: "Extras" },
  ])("em extras mostra $label sem barra", async ({ extend, beyond, label }) => {
    serve(withGoal({ done: 12, total: 12, remaining: 0, beyond }));
    await renderSession({ extend });

    expect(screen.getByText(label)).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
  });

  it("a faixa acompanha a fase: Mostrar resposta e depois as notas", async () => {
    serve(session(reviewCard()));
    const { user } = await renderSession();

    expect(band()).toHaveTextContent(/^Mostrar resposta$/);
    await user.click(screen.getByRole("button", { name: "Mostrar resposta" }));

    expect(band()).toHaveTextContent(/Again.*Hard.*Good.*Easy/);
    expect(screen.queryByRole("button", { name: "Mostrar resposta" })).not.toBeInTheDocument();
  });

  it("na escuta a faixa mostra a resposta", async () => {
    serve(session(listeningCard()));
    server.use(
      http.post("/api/v1/cards/{card_id}/exercise/reveal", ({ response }) =>
        response(200).json(revealResponse()),
      ),
    );
    const { user } = await renderSession();

    await user.click(screen.getByRole("button", { name: "Mostrar resposta" }));

    expect(await screen.findByRole("button", { name: /^Good/ })).toBeInTheDocument();
  });

  it("na múltipla escolha a faixa fica vazia e a resposta vem com ícone e texto", async () => {
    serve(session(multipleChoiceCard()));
    server.use(
      http.post("/api/v1/cards/{card_id}/exercise/reveal", ({ response }) =>
        response(200).json(revealResponse({ correct_index: 0 })),
      ),
    );
    const { user } = await renderSession();

    expect(band()).toHaveTextContent(/^$/);
    await user.click(screen.getByRole("button", { name: "render-se" }));

    const status = await screen.findByRole("status");
    expect(status).toHaveTextContent("Resposta errada");
    expect(status.querySelector("svg")).not.toBeNull();
  });

  it("na lacuna a faixa tem Dica e Enviar", async () => {
    serve(session(gapCard()));
    await renderSession();

    expect(band()).toHaveTextContent(/^Dica.*Enviar$/);
  });

  it("a faixa fixa da lacuna fica fora do elemento animado", async () => {
    serve(session(gapCard()));
    await renderSession();

    // Um ancestral com transform prenderia a faixa `fixed` ao cartão durante a entrada.
    expect(band().closest("[class*='animate-']")).toBeNull();
    expect(document.querySelector("[class*='animate-card-enter']")).not.toBeNull();
  });

  it("a entrada se repete no cartão novo, mas não ao revelar a resposta", async () => {
    serve(session(reviewCard()));
    server.use(
      http.post("/api/v1/cards/{card_id}/reviews", ({ response }) =>
        response.untyped(
          HttpResponse.json({
            review_id: "55555555-5555-4555-8555-555555555555",
            session: session(reviewCard({ version: 99 })),
          }),
        ),
      ),
    );
    const { user } = await renderSession();
    const entrance = () => document.querySelector("[class*='animate-card-enter']");
    const first = entrance();
    expect(first).not.toBeNull();

    await user.click(within(band()).getByRole("button", { name: /Mostrar resposta/ }));
    expect(entrance()).toBe(first);

    await user.click(await screen.findByRole("button", { name: /^Good/ }));
    await screen.findByRole("button", { name: /Mostrar resposta/ });
    expect(entrance()).not.toBeNull();
    expect(entrance()).not.toBe(first);
  });

  it("a legenda das notas fica no menu e os atalhos não dão nota com ele aberto", async () => {
    serve(session(reviewCard()));
    const requests = captureGrade();
    const { user } = await renderSession();
    await user.keyboard(" ");

    await user.click(screen.getByRole("button", { name: "Mais opções" }));
    await screen.findByRole("menu");
    await user.keyboard("3");
    expect(requests).toHaveLength(0);

    await user.click(screen.getByRole("menuitem", { name: "O que significa cada nota" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("Lembrei na hora, sem esforço.");
    await user.keyboard("1");
    await user.keyboard("{Enter}");
    expect(requests).toHaveLength(0);
  });

  it("mostra os atalhos só no desktop", async () => {
    mockDesktop();
    serve(session(reviewCard()));
    const { user } = await renderSession();

    expect(screen.getByText("Espaço")).toHaveAttribute("aria-hidden", "true");
    await user.keyboard(" ");

    for (const key of ["1", "2", "3", "4"]) {
      expect(screen.getByText(key, { selector: "kbd" })).toBeInTheDocument();
    }
  });

  it("no celular não há atalhos", async () => {
    serve(session(reviewCard()));
    await renderSession();

    expect(document.querySelector("kbd")).toBeNull();
  });

  it("sem cartão ao abrir mantém a navegação; depois de uma nota, não", async () => {
    serve(session(null));
    const first = await renderWithRouter(<ReviewSession extend={false} />, { path: "/review" });
    expect(await screen.findByRole("heading", { name: "Tudo em dia!" })).toBeInTheDocument();
    expect(nav()).toBeInTheDocument();
    first.unmount();

    serve(session(reviewCard({ ...recognitionCard() })));
    captureGrade();
    const { user } = await renderSession();
    await user.keyboard(" ");
    await user.keyboard("3");

    expect(await screen.findByRole("heading", { name: "Sessão concluída" })).toBeInTheDocument();
    expect(nav()).not.toBeInTheDocument();
    // No resumo, a saída são os botões dele: do topo só resta o desfazer.
    expect(screen.queryByRole("link", { name: "Encerrar revisão" })).not.toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Voltar ao início" })).toHaveAttribute("href", "/");
  });

  it("erro ao carregar no desktop mantém o menu e não repete a consulta", async () => {
    mockDesktop();
    let calls = 0;
    server.use(
      http.get("/api/v1/review/session", ({ response }) => {
        calls += 1;
        return response.untyped(HttpResponse.json({}, { status: 500 }));
      }),
    );
    await renderWithRouter(<ReviewSession extend={false} />, { path: "/review" });

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível carregar a revisão",
    );
    expect(nav()).toBeInTheDocument();
    await new Promise((resolve) => setTimeout(resolve, 100));
    expect(calls).toBe(1);
  });
});
