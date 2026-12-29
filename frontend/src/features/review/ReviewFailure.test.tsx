import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import type { components } from "@/api/schema";
import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { mockDesktop } from "@/test/viewport";

import { ReviewSession } from "./ReviewSession";
import {
  gapCard,
  listeningCard,
  multipleChoiceCard,
  revealResponse,
  reviewCard,
  session,
} from "./test-data";

type Schemas = components["schemas"];
type RevealBody =
  | Schemas["RevealChoiceRequest"]
  | Schemas["RevealListeningRequest"]
  | Schemas["RevealSwitchRequest"]
  | Schemas["RevealGapRequest"];

const OFFLINE = "Você está sem internet";
const NO_REPLY = "O Nexo não respondeu";
// 4xx: falha na hora, sem a repetição automática de 1 s.
const fail = () => HttpResponse.json({}, { status: 422 });

function goOffline() {
  const spy = vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
  onTestFinished(() => {
    spy.mockRestore();
  });
  return spy;
}

/** `reveal` e `hint` falham até `recover`. */
function failing(reveal: Parameters<typeof revealResponse>[0] = {}) {
  let down = true;
  const reveals: RevealBody[] = [];
  server.use(
    http.post("/api/v1/cards/{card_id}/exercise/reveal", async ({ request, response }) => {
      reveals.push(await request.json());
      return response.untyped(down ? fail() : HttpResponse.json(revealResponse(reveal)));
    }),
    http.post("/api/v1/cards/{card_id}/exercise/hint", ({ response }) =>
      response.untyped(down ? fail() : HttpResponse.json({ hints: ["g___ u_"] })),
    ),
  );
  return {
    reveals,
    recover: () => {
      down = false;
    },
  };
}

async function render(card: Parameters<typeof session>[0], findText: string) {
  server.use(
    http.get("/api/v1/review/session", ({ response }) => response(200).json(session(card))),
  );
  await renderWithRouter(<ReviewSession extend={false} />, { path: "/review" });
  await screen.findByText(findText, { ignore: "mark, script, style" });
  return userEvent.setup();
}

const band = () => within(screen.getByRole("group", { name: "Ações do cartão" }));
const button = (name: string | RegExp) => screen.getByRole("button", { name });

describe("falha na revisão", () => {
  it.each([
    [true, `${OFFLINE}Sua resposta continua marcada. Quando a conexão voltar, tente de novo.`],
    [false, `${NO_REPLY}Sua resposta continua marcada. Espere alguns segundos e tente de novo.`],
  ])("múltipla escolha (sem internet: %s): repete a mesma opção", async (offline, text) => {
    if (offline) goOffline();
    const { reveals, recover } = failing({ correct_index: 0 });
    const user = await render(multipleChoiceCard(), "give up");

    await user.click(button("desistir"));
    expect(await band().findByRole("alert")).toHaveTextContent(text);
    expect(button("desistir")).toHaveAttribute("data-chosen", "true");

    recover();
    await user.click(button("Tentar de novo"));
    expect(await screen.findByText("to stop doing something")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(reveals).toHaveLength(2);
    expect(reveals[1]).toEqual(reveals[0]);
  });

  it("múltipla escolha: tocar em outra opção também é nova tentativa", async () => {
    const { reveals, recover } = failing({ correct_index: 1 });
    const user = await render(multipleChoiceCard(), "give up");
    await user.click(button("desistir"));
    await screen.findByRole("alert");

    recover();
    await user.click(button("render-se"));

    expect(await screen.findByText("to stop doing something")).toBeInTheDocument();
    expect(reveals[1]).toMatchObject({ kind: "choice", choice_index: 1 });
  });

  it("o tipo do aviso é o do momento da falha, e ele sai na nova tentativa", async () => {
    const onLine = goOffline();
    failing();
    const user = await render(multipleChoiceCard(), "give up");
    await user.click(button("desistir"));
    expect(await screen.findByRole("alert")).toHaveTextContent(OFFLINE);

    onLine.mockReturnValue(true);
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => (release = resolve));
    server.use(
      http.post("/api/v1/cards/{card_id}/exercise/reveal", async ({ response }) => {
        await held;
        return response.untyped(fail());
      }),
    );
    await user.click(button("Tentar de novo"));
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    release();
    expect(await screen.findByRole("alert")).toHaveTextContent(NO_REPLY);
  });

  it.each([
    ["múltipla escolha", multipleChoiceCard(), "give up"],
    ["escuta", listeningCard(), "Ouça a frase"],
  ])("%s: a troca que falha é repetida", async (_, card, text) => {
    const { reveals, recover } = failing();
    const user = await render(card, text);

    await user.click(button("Trocar para reconhecimento"));
    expect(await band().findByRole("alert")).toHaveTextContent("Seu cartão continua aqui.");

    recover();
    await user.click(button("Tentar de novo"));
    expect(await screen.findByText("Reconhecimento")).toBeInTheDocument();
    expect(reveals.map((body) => body.kind)).toEqual(["switch", "switch"]);
  });

  it("escuta: repete a resposta", async () => {
    const { reveals, recover } = failing();
    const user = await render(listeningCard(), "Ouça a frase");

    await user.click(button("Mostrar resposta"));
    expect(await band().findByRole("alert")).toHaveTextContent("Seu cartão continua aqui.");
    expect(screen.queryByRole("button", { name: "Mostrar resposta" })).not.toBeInTheDocument();

    recover();
    await user.click(button("Tentar de novo"));
    expect(await screen.findByText("to stop doing something")).toBeInTheDocument();
    expect(reveals.map((body) => body.kind)).toEqual(["listening", "listening"]);
  });

  it("lacuna: mantém o texto e reenvia o que está escrito no momento", async () => {
    goOffline();
    const { reveals, recover } = failing({ result: "correct", expected_parts: ["gave up"] });
    const user = await render(gapCard(1), "Complete a frase");
    await user.type(screen.getByRole("textbox"), "gave");
    await user.click(button("Enviar"));

    expect(await band().findByRole("alert")).toHaveTextContent(
      `${OFFLINE}O que você escreveu continua aqui. Quando a conexão voltar, tente de novo.`,
    );
    expect(screen.getByRole("textbox")).toHaveValue("gave");
    expect(screen.queryByRole("button", { name: "Enviar" })).not.toBeInTheDocument();

    recover();
    await user.type(screen.getByRole("textbox"), " up");
    await user.click(button("Tentar de novo"));
    expect(await screen.findByText("to stop doing something")).toBeInTheDocument();
    expect(reveals[1]).toMatchObject({ kind: "gap", parts: ["gave up"] });
  });

  it.each(["Dica", "Trocar para reconhecimento"])(
    "lacuna: %s que falha não muda o Enviar",
    async (action) => {
      failing();
      const user = await render(gapCard(1), "Complete a frase");

      await user.click(button(action));
      expect(await band().findByRole("alert")).toHaveTextContent("Seu cartão continua aqui.");
      expect(button("Enviar")).toBeEnabled();
      expect(button(action)).toBeEnabled();
      expect(screen.queryByRole("button", { name: "Tentar de novo" })).not.toBeInTheDocument();
    },
  );

  it.each([
    [true, "Você está sem internet. Quando a conexão voltar, toque na nota de novo."],
    [false, "O Nexo não respondeu. Espere alguns segundos e toque na nota de novo."],
  ])("nota (sem internet: %s): só é salva ao tocar de novo", async (offline, text) => {
    if (offline) goOffline();
    const ratings: string[] = [];
    server.use(
      http.post("/api/v1/cards/{card_id}/reviews", async ({ request, response }) => {
        ratings.push((await request.json()).rating);
        if (ratings.length === 1) return response.untyped(HttpResponse.error());
        return response.untyped(
          HttpResponse.json({
            review_id: "55555555-5555-4555-8555-555555555555",
            session: session(null),
          }),
        );
      }),
    );
    const user = await render(reviewCard(), "give up");
    await user.keyboard(" ");
    await user.click(button(/^Good/));

    expect(await band().findByRole("alert")).toHaveTextContent(`Sua nota não foi salva${text}`);
    expect(screen.queryByRole("button", { name: "Tentar de novo" })).not.toBeInTheDocument();
    // Mais que o 1 s da repetição automática das outras ações.
    await new Promise((resolve) => setTimeout(resolve, 1_200));
    expect(ratings).toEqual(["good"]);

    await user.click(button(/^Good/));
    await vi.waitFor(() => {
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /^Good/ })).not.toBeInTheDocument();
    });
    expect(ratings).toEqual(["good", "good"]);
  });

  it("no desktop, o espaço continua mostrando a resposta da escuta depois da falha", async () => {
    mockDesktop();
    const { recover } = failing();
    const user = await render(listeningCard(), "Ouça a frase");
    await user.keyboard(" ");
    await screen.findByRole("alert");

    recover();
    await user.keyboard(" ");
    expect(await screen.findByText("to stop doing something")).toBeInTheDocument();
  });

  it("a folga do conteúdo acompanha a faixa só enquanto há aviso", async () => {
    const height = () => document.documentElement.style.getPropertyValue("--action-band-height");
    const { recover } = failing({ correct_index: 0 });
    const user = await render(multipleChoiceCard(), "give up");
    expect(height()).toBe("");
    await user.click(button("desistir"));
    await screen.findByRole("alert");
    expect(height()).toBe("0px"); // o jsdom não calcula layout

    recover();
    await user.click(button("Tentar de novo"));
    await screen.findByText("to stop doing something");
    expect(height()).toBe("");
  });
});
