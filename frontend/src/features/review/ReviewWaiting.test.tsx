import { act, cleanup, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import { http } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { SAVING_MESSAGE, SLOW_MESSAGE } from "./labels";
import { ReviewSession } from "./ReviewSession";
import {
  listeningCard,
  multipleChoiceCard,
  revealResponse,
  reviewCard,
  session,
} from "./test-data";

const REVIEW_ID = "55555555-5555-4555-8555-555555555555";

/** Resposta presa até o teste liberar. */
function gate() {
  let release: () => void = () => undefined;
  const held = new Promise<void>((resolve) => (release = resolve));
  return {
    held,
    release: () => {
      release();
    },
  };
}

function holdReveal(reply: () => Response) {
  const { held, release } = gate();
  server.use(
    http.post("/api/v1/cards/{card_id}/exercise/reveal", async ({ response }) => {
      await held;
      return response.untyped(reply());
    }),
  );
  return release;
}

function holdGrade() {
  const { held, release } = gate();
  server.use(
    http.post("/api/v1/cards/{card_id}/reviews", async ({ response }) => {
      await held;
      return response.untyped(HttpResponse.json({ review_id: REVIEW_ID, session: session(null) }));
    }),
  );
  return release;
}

const correct = () => HttpResponse.json(revealResponse({ correct_index: 0 }));

async function render(card: Parameters<typeof session>[0], findText: string) {
  server.use(
    http.get("/api/v1/review/session", ({ response }) => response(200).json(session(card))),
  );
  await renderWithRouter(<ReviewSession extend={false} />, { path: "/review" });
  await screen.findByText(findText, { ignore: "mark, script, style" });
  vi.useFakeTimers({ shouldAdvanceTime: true });
  return userEvent.setup({ advanceTimers: vi.advanceTimersByTime.bind(vi) });
}

const advance = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
const spinner = () => screen.queryByTestId("wait-spinner");

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe("espera na revisão", () => {
  it("marca a opção na hora, gira depois de 300 ms e avisa aos 4 s", async () => {
    const release = holdReveal(correct);
    const user = await render(multipleChoiceCard(), "give up");

    await user.click(screen.getByRole("button", { name: "desistir" }));

    const chosen = screen.getByRole("button", { name: "desistir" });
    expect(chosen).toHaveAttribute("data-checking", "true");
    expect(screen.getByRole("button", { name: "levantar" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "levantar" })).not.toHaveAttribute("data-checking");
    expect(spinner()).not.toBeInTheDocument();

    await advance(300);
    expect(chosen).toContainElement(spinner());
    expect(screen.queryByText(SLOW_MESSAGE)).not.toBeInTheDocument();

    await advance(3_700);
    expect(screen.getByRole("status")).toHaveTextContent(SLOW_MESSAGE);

    release();
    expect(await screen.findByText("to stop doing something")).toBeInTheDocument();
    expect(screen.queryByText(SLOW_MESSAGE)).not.toBeInTheDocument();
    expect(spinner()).not.toBeInTheDocument();
  });

  it("depois de uma falha, a opção não fica marcada ao trocar para reconhecimento", async () => {
    server.use(
      http.post("/api/v1/cards/{card_id}/exercise/reveal", ({ response }) =>
        response.untyped(HttpResponse.json({ detail: { code: "invalid" } }, { status: 422 })),
      ),
    );
    const user = await render(multipleChoiceCard(), "give up");
    await user.click(screen.getByRole("button", { name: "desistir" }));
    await screen.findByRole("alert");
    expect(screen.getByRole("button", { name: "desistir" })).not.toHaveAttribute("data-checking");

    const release = holdReveal(correct);
    await user.click(screen.getByRole("button", { name: "Trocar para reconhecimento" }));

    expect(screen.getByRole("button", { name: "desistir" })).not.toHaveAttribute("data-checking");
    release();
  });

  it("escuta avisa aos 4 s", async () => {
    const release = holdReveal(() => HttpResponse.json(revealResponse({})));
    const user = await render(listeningCard(), "Ouça a frase");

    await user.click(screen.getByRole("button", { name: /Mostrar resposta/ }));
    expect(screen.queryByText(SLOW_MESSAGE)).not.toBeInTheDocument();
    await advance(4_000);

    expect(screen.getByRole("status")).toHaveTextContent(SLOW_MESSAGE);
    release();
    expect(await screen.findByRole("button", { name: /Good/ })).toBeEnabled();
    expect(screen.queryByText(SLOW_MESSAGE)).not.toBeInTheDocument();
  });

  it.each(["clique", "teclado"])("indicador só no botão da nota tocada (%s)", async (how) => {
    const release = holdGrade();
    const user = await render(reviewCard(), "give up");
    await user.keyboard(" ");

    if (how === "clique") await user.click(screen.getByRole("button", { name: /^Hard/ }));
    else await user.keyboard("2");

    expect(spinner()).not.toBeInTheDocument();
    await advance(300);

    const touched = screen.getByRole("button", { name: `${SAVING_MESSAGE} Hard` });
    expect(touched).toContainElement(spinner());
    expect(touched).toBeDisabled();
    expect(screen.getByRole("status")).toHaveTextContent(SAVING_MESSAGE);
    expect(screen.getByRole("button", { name: /^Good/ })).toBeDisabled();
    release();
    await vi.waitFor(() => {
      expect(spinner()).not.toBeInTheDocument();
    });
  });
});
