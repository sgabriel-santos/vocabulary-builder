import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";
import { StrictMode } from "react";

import { emptyProgress, http } from "@/test/handlers";
import {
  installFakePush,
  removeFakePush,
  serveDeviceRegistration,
  serveReminders,
  USER_ID,
} from "@/test/push";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";
import { mockReducedMotion } from "@/test/viewport";

import { ReviewSession } from "./ReviewSession";
import { reviewCard, session } from "./test-data";

const DONE = {
  done_reviews: 12,
  done_new: 2,
  answers_today: 6,
  correct_today: 5,
  tomorrow_reviews: 7,
  tomorrow_new: 2,
  has_any_card: true,
  goal: { done: 14, total: 14, remaining: 0, beyond: 3 },
};

const REVIEW_ID = "55555555-5555-4555-8555-555555555555";

/** A meta já veio batida: sem comemoração. Com `goalOpen`, a última nota a bate. */
async function finish({ goalOpen = false, strict = false } = {}) {
  const goal = goalOpen ? { done: 13, total: 14, remaining: 1, beyond: 3 } : DONE.goal;
  server.use(
    http.get("/api/v1/review/session", ({ response }) =>
      response(200).json(session(reviewCard(), { goal })),
    ),
    http.post("/api/v1/cards/{card_id}/reviews", ({ response }) =>
      response.untyped(HttpResponse.json({ review_id: REVIEW_ID, session: session(null, DONE) })),
    ),
  );
  const screenUnderTest = <ReviewSession extend={false} />;
  const result = await renderWithRouter(
    strict ? <StrictMode>{screenUnderTest}</StrictMode> : screenUnderTest,
    { path: "/review" },
  );
  await screen.findByRole("group", { name: "Ações do cartão" });
  const user = userEvent.setup({ advanceTimers: (ms) => vi.advanceTimersByTime(ms) });
  await user.keyboard(" ");
  await user.keyboard("3");
  await screen.findByRole("link", { name: "Voltar ao início" });
  return { ...result, user };
}

function serveStreak(current_streak: number) {
  server.use(
    http.get("/api/v1/progress", ({ response }) =>
      response(200).json({ ...emptyProgress(), situation: "studied_today", current_streak }),
    ),
  );
}

function captureOffers() {
  const offers: string[] = [];
  server.use(
    http.post("/api/v1/reminders/offers", async ({ request, response }) => {
      offers.push((await request.json()).offer);
      return response(200).json({
        status: "never",
        reminder_time: "19:00",
        offer: null,
        first_word_available: false,
        next_reminder: "tomorrow",
        time_zone: "America/Sao_Paulo",
        vapid_public_key: "AQID",
      });
    }),
  );
  return offers;
}

const wait = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
const panel = () => screen.queryByRole("dialog");
const findPanel = () => screen.findByRole("dialog");
const headline = () => screen.getByRole("heading", { level: 1 }).closest("[tabindex='-1']");

const LINKS = ["Voltar ao início", "Praticar frases", "Continuar revisando · 3"] as const;

/** Toca no link antes da hora: o painel abre e a tela fica onde está. */
async function tapEarly(name: (typeof LINKS)[number]) {
  const { user, router } = await finish();
  await waitFor(() => {
    expect(screen.getByRole("link", { name })).toBeInTheDocument();
  });
  await wait(200);

  await user.click(screen.getByRole("link", { name }));
  expect(await findPanel()).toBeInTheDocument();
  expect(router.state.location.pathname).toBe("/review");
  return { user, router };
}

async function expectDestination(
  router: Awaited<ReturnType<typeof finish>>["router"],
  name: (typeof LINKS)[number],
) {
  const path = { "Voltar ao início": "/", "Praticar frases": "/practice" }[name as string];
  await waitFor(() => {
    if (path) expect(router.state.location.pathname).toBe(path);
    else expect(router.state.location.search).toEqual({ extend: true });
  });
}

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ["setTimeout", "clearTimeout"] });
});

afterEach(() => {
  vi.useRealTimers();
  removeFakePush();
});

describe("momento do painel", () => {
  it("sem comemoração, abre depois de 1,5 s", async () => {
    installFakePush();
    serveReminders({ offer: "first" });
    await finish();

    await wait(800);
    expect(panel()).not.toBeInTheDocument();
    await wait(800);

    expect(await findPanel()).toHaveAccessibleName("Quer um lembrete amanhã?");
    expect(panel()).toHaveAccessibleDescription(
      "Às 19h, só se você ainda não tiver estudado. Se a ofensiva estiver em risco, mais um aviso às 21h30.",
    );
  });

  it("com comemoração, só depois de 3 s", async () => {
    installFakePush();
    serveReminders({ offer: "first" });
    await finish({ goalOpen: true });

    await wait(2_300);
    expect(panel()).not.toBeInTheDocument();
    await wait(800);

    expect(await findPanel()).toBeInTheDocument();
  });

  it("registra a oferta uma vez, inclusive no StrictMode", async () => {
    installFakePush();
    serveReminders({ offer: "first" });
    const offers = captureOffers();
    await finish({ strict: true });
    await wait(1_600);
    await findPanel();

    await waitFor(() => {
      expect(offers).toEqual(["first"]);
    });
    await wait(1_000);
    expect(offers).toEqual(["first"]);
  });

  it("meta batida com 'reduzir movimento', abre depois de 1,5 s", async () => {
    installFakePush();
    serveReminders({ offer: "first" });
    mockReducedMotion();
    await finish({ goalOpen: true });

    await wait(800);
    expect(panel()).not.toBeInTheDocument();
    await wait(800);

    expect(await findPanel()).toBeInTheDocument();
  });

  it.each(LINKS)("'%s' antes da hora abre o painel e segue depois do 'Agora não'", async (name) => {
    installFakePush();
    serveReminders({ offer: "first" });
    const { user, router } = await tapEarly(name);

    await user.click(screen.getByRole("button", { name: "Agora não" }));

    await expectDestination(router, name);
  });

  it.each([
    ["Voltar ao início", "granted"],
    ["Praticar frases", "denied"],
    ["Continuar revisando · 3", "default"],
  ] as const)("'%s' antes da hora segue depois da permissão '%s'", async (name, answer) => {
    const push = installFakePush();
    serveReminders({ offer: "first" });
    serveDeviceRegistration();
    push.notification.requestPermission.mockImplementation(() => {
      push.notification.permission = answer;
      return Promise.resolve(answer);
    });
    const { user, router } = await tapEarly(name);

    await user.click(screen.getByRole("button", { name: "Quero o lembrete" }));

    await expectDestination(router, name);
  });

  it("falha ao registrar segura o destino até a resposta seguinte", async () => {
    installFakePush({ permission: "granted" });
    serveReminders({ offer: "first" });
    server.use(
      http.put("/api/v1/reminders/device", ({ response }) =>
        response.untyped(HttpResponse.json({}, { status: 500 })),
      ),
    );
    const { user, router } = await tapEarly("Praticar frases");

    await user.click(screen.getByRole("button", { name: "Quero o lembrete" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/review");

    serveDeviceRegistration();
    await user.click(screen.getByRole("button", { name: "Quero o lembrete" }));

    await expectDestination(router, "Praticar frases");
  });

  it("sem oferta, o link funciona normalmente", async () => {
    installFakePush();
    serveReminders({ offer: null });
    const { user, router } = await finish();
    await wait(200);

    await user.click(screen.getByRole("link", { name: "Praticar frases" }));

    await waitFor(() => {
      expect(router.state.location.pathname).toBe("/practice");
    });
    expect(panel()).not.toBeInTheDocument();
  });

  it("desfazer cancela a espera", async () => {
    installFakePush();
    serveReminders({ offer: "first" });
    const offers = captureOffers();
    server.use(
      http.post("/api/v1/reviews/{review_id}/undo", ({ response }) =>
        response.untyped(HttpResponse.json(session(reviewCard()))),
      ),
    );
    const { user } = await finish();

    await user.click(screen.getByRole("button", { name: "Desfazer" }));
    await screen.findByRole("group", { name: "Ações do cartão" });
    await wait(4_000);

    expect(panel()).not.toBeInTheDocument();
    expect(offers).toEqual([]);
  });

  it("não abre com o 'Desfazer' ainda sem resposta", async () => {
    installFakePush();
    serveReminders({ offer: "first" });
    const offers = captureOffers();
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    server.use(
      http.post("/api/v1/reviews/{review_id}/undo", async ({ response }) => {
        await gate;
        return response.untyped(HttpResponse.json(session(reviewCard())));
      }),
    );
    const { user } = await finish();

    await user.click(screen.getByRole("button", { name: "Desfazer" }));
    await wait(4_000);
    expect(panel()).not.toBeInTheDocument();

    release();
    await screen.findByRole("group", { name: "Ações do cartão" });
    expect(panel()).not.toBeInTheDocument();
    expect(offers).toEqual([]);
  });

  it.each([
    ["no computador", { userAgent: "Mozilla/5.0 (X11; Linux x86_64)" }],
    ["com a permissão bloqueada", { permission: "denied" as const }],
  ])("não oferece %s", async (_, options) => {
    installFakePush(options);
    serveReminders({ offer: "first" });
    await finish();

    await wait(4_000);

    expect(panel()).not.toBeInTheDocument();
  });
});

describe("respostas", () => {
  async function openPanel(overrides: Parameters<typeof serveReminders>[0] = { offer: "first" }) {
    serveReminders(overrides);
    captureOffers();
    const result = await finish();
    await wait(1_600);
    await findPanel();
    return result;
  }

  it("o foco fica preso no painel", async () => {
    installFakePush();
    const { user } = await openPanel();
    await waitFor(() => {
      expect(panel()).toContainElement(document.activeElement as HTMLElement);
    });

    for (let i = 0; i < 4; i++) {
      await user.tab();
      await waitFor(() => {
        expect(panel()).toContainElement(document.activeElement as HTMLElement);
      });
    }
  });

  it("'Agora não' não pede permissão e devolve o foco à tela", async () => {
    const push = installFakePush();
    const { user } = await openPanel();
    await waitFor(() => {
      expect(panel()).toContainElement(document.activeElement as HTMLElement);
    });

    await user.click(screen.getByRole("button", { name: "Agora não" }));
    await wait(500);

    expect(panel()).not.toBeInTheDocument();
    expect(push.notification.requestPermission).not.toHaveBeenCalled();
    expect(headline()).toHaveFocus();
  });

  it("Esc equivale a 'Agora não'", async () => {
    installFakePush();
    const { user } = await openPanel();

    await user.keyboard("{Escape}");

    await waitFor(() => {
      expect(panel()).not.toBeInTheDocument();
    });
  });

  it("tocar fora equivale a 'Agora não'", async () => {
    const push = installFakePush();
    const { user } = await openPanel();

    const overlay = document.querySelector("[data-slot='dialog-overlay']");
    if (!overlay) throw new Error("sem sobreposição");
    await user.click(overlay);

    await waitFor(() => {
      expect(panel()).not.toBeInTheDocument();
    });
    expect(push.notification.requestPermission).not.toHaveBeenCalled();
  });

  it("o voltar do Android fecha o painel", async () => {
    installFakePush();
    const watchers: { onclose: (() => void) | null }[] = [];
    vi.stubGlobal(
      "CloseWatcher",
      class {
        onclose: (() => void) | null = null;
        constructor() {
          watchers.push(this);
        }
        destroy() {
          this.onclose = null;
        }
      },
    );
    await openPanel();

    act(() => {
      watchers.at(-1)?.onclose?.();
    });

    await waitFor(() => {
      expect(panel()).not.toBeInTheDocument();
    });
  });

  it("aceitar registra o aparelho e confirma na tela", async () => {
    const push = installFakePush();
    const sent = serveDeviceRegistration();
    const { user } = await openPanel();
    push.notification.requestPermission.mockImplementation(() => {
      push.notification.permission = "granted";
      return Promise.resolve("granted");
    });

    await user.click(screen.getByRole("button", { name: "Quero o lembrete" }));

    expect(await screen.findByText("Combinado!")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Combinado! Amanhã às 19h, se você ainda não tiver estudado.",
    );
    expect(panel()).not.toBeInTheDocument();
    expect(sent).toHaveLength(1);
    expect(sent[0]?.activate).toBe(true);
  });

  it("espera o Android com o botão desabilitado; 'Agora não' descarta a resposta", async () => {
    const push = installFakePush();
    const sent = serveDeviceRegistration();
    let answer: (permission: NotificationPermission) => void = () => undefined;
    push.notification.requestPermission.mockReturnValue(
      new Promise((resolve) => {
        answer = resolve;
      }),
    );
    const { user } = await openPanel();

    await user.click(screen.getByRole("button", { name: "Quero o lembrete" }));
    expect(screen.getByRole("button", { name: "Aguardando permissão…" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Agora não" }));
    push.notification.permission = "granted";
    await act(async () => {
      answer("granted");
      await vi.advanceTimersByTimeAsync(500);
    });

    expect(panel()).not.toBeInTheDocument();
    expect(sent).toHaveLength(0);
    expect(localStorage.getItem("reminders:accepted")).toBeNull();
  });

  it.each(["denied", "default"] as const)("resposta '%s' fecha sem mensagem", async (answer) => {
    const push = installFakePush();
    push.notification.requestPermission.mockResolvedValue(answer);
    const { user } = await openPanel();

    await user.click(screen.getByRole("button", { name: "Quero o lembrete" }));

    await waitFor(() => {
      expect(panel()).not.toBeInTheDocument();
    });
    expect(screen.queryByText("Combinado!")).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("falha ao registrar mantém a oferta aberta", async () => {
    installFakePush({ permission: "granted" });
    server.use(
      http.put("/api/v1/reminders/device", ({ response }) =>
        response.untyped(HttpResponse.json({}, { status: 500 })),
      ),
    );
    const { user } = await openPanel();

    await user.click(screen.getByRole("button", { name: "Quero o lembrete" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível ativar os lembretes. Tente novamente.",
    );
    expect(screen.getByRole("button", { name: "Quero o lembrete" })).toBeEnabled();
  });

  it("a segunda oferta usa o número da ofensiva e o horário da conta", async () => {
    installFakePush();
    serveStreak(5);
    await openPanel({ offer: "second", reminder_time: "20:00" });

    expect(panel()).toHaveAccessibleName("5 dias seguidos! Quer ajuda para manter?");
    expect(panel()).toHaveAccessibleDescription(
      "A gente avisa às 20h se você ainda não tiver estudado.",
    );
  });

  it("em outro celular, oferece uma vez por conta", async () => {
    installFakePush();
    serveReminders({ status: "on" });
    const offers = captureOffers();
    const first = await finish();
    await wait(1_600);
    expect(await findPanel()).toHaveAccessibleName("Quer os lembretes neste celular também?");
    expect(localStorage.getItem("reminders:offered")).toBe(JSON.stringify([USER_ID]));
    expect(offers).toEqual([]);
    first.unmount();

    await finish();
    await wait(4_000);

    expect(panel()).not.toBeInTheDocument();
  });
});
