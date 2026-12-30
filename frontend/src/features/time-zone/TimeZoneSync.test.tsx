import { onlineManager } from "@tanstack/react-query";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { components } from "@/api/schema";
import { PROGRESS_KEY } from "@/features/progress/queries";
import { ReviewSession } from "@/features/review/ReviewSession";
import { SESSION_KEY } from "@/features/review/session-query";
import { reviewCard, session } from "@/features/review/test-data";
import { http } from "@/test/handlers";
import { installFakePush, removeFakePush, USER_ID } from "@/test/push";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

import { TimeZoneSync } from "./TimeZoneSync";

type Report = components["schemas"]["TimeZoneRequest"];
type Reply = components["schemas"]["TimeZoneResponse"];

const SAME: Reply = { time_zone: "America/Sao_Paulo", changed: false };
const MOVED: Reply = { time_zone: "America/Manaus", changed: true };
const DESKTOP_AGENT = "Mozilla/5.0 (X11; Linux x86_64) Chrome/140";

/** Uma resposta por envio; a última se repete. */
function serveReports(...replies: Reply[]) {
  const sent: Report[] = [];
  server.use(
    http.get("/api/v1/auth/me", ({ response }) =>
      response(200).json({ id: USER_ID, email: "ana@example.com" }),
    ),
    http.put("/api/v1/time-zone", async ({ request, response }) => {
      sent.push(await request.json());
      return response(200).json(replies[Math.min(sent.length, replies.length) - 1] ?? SAME);
    }),
  );
  return sent;
}

async function renderSync() {
  const result = await renderWithRouter(<TimeZoneSync />);
  const invalidate = vi.spyOn(result.queryClient, "invalidateQueries");
  return { ...result, invalidate };
}

// `bubbles` como no navegador: o TanStack Query ouve o evento em `window`.
const comeBack = () => document.dispatchEvent(new Event("visibilitychange", { bubbles: true }));

/** Espera o envio terminar: antes disso um novo é descartado. */
const settle = () => new Promise((resolve) => setTimeout(resolve, 50));

function hidePage() {
  vi.spyOn(document, "visibilityState", "get").mockReturnValue("hidden");
}

afterEach(removeFakePush);

describe("TimeZoneSync", () => {
  it("informa o fuso ao montar e ao voltar ao app, como celular", async () => {
    installFakePush();
    const sent = serveReports(SAME);
    const { invalidate } = await renderSync();
    await waitFor(() => {
      expect(sent).toHaveLength(1);
    });
    await settle();
    comeBack();

    await waitFor(() => {
      expect(sent).toHaveLength(2);
    });
    await settle();
    expect(sent[0]).toEqual({
      time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone,
      device: "phone",
    });
    expect(invalidate).not.toHaveBeenCalled();
  });

  it("no computador se apresenta como computador", async () => {
    installFakePush({ userAgent: DESKTOP_AGENT });
    const sent = serveReports(SAME);
    await renderSync();

    await waitFor(() => {
      expect(sent).toMatchObject([{ device: "computer" }]);
    });
  });

  it("não envia com a página oculta", async () => {
    installFakePush();
    hidePage();
    const sent = serveReports(SAME);
    await renderSync();
    comeBack();
    await settle();

    expect(sent).toEqual([]);
  });

  it("não envia de novo com um envio em curso", async () => {
    installFakePush();
    const sent = serveReports(SAME);
    await renderSync();
    comeBack();
    comeBack();
    await waitFor(() => {
      expect(sent).toHaveLength(1);
    });
    await settle();

    expect(sent).toHaveLength(1);
  });

  it.each<[string, Reply[]]>([
    ["por este aparelho", [MOVED]],
    ["por outro aparelho", [SAME, { time_zone: "America/Manaus", changed: false }]],
  ])("atualiza as telas do dia quando o fuso muda %s", async (_, replies) => {
    installFakePush();
    const sent = serveReports(...replies);
    const { invalidate } = await renderSync();
    await waitFor(() => {
      expect(sent).toHaveLength(1);
    });
    await settle();
    if (replies.length > 1) comeBack();

    await waitFor(() => {
      expect(invalidate).toHaveBeenCalledWith({ queryKey: PROGRESS_KEY });
    });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: SESSION_KEY });
  });

  it("na revisão, mantém o cartão e a resposta aberta sem buscar a sessão", async () => {
    installFakePush();
    hidePage();
    const sent = serveReports(MOVED);
    let fetched = 0;
    server.use(
      http.get("/api/v1/review/session", ({ response }) => {
        fetched += 1;
        return response(200).json(session(reviewCard()));
      }),
    );
    const { queryClient } = await renderWithRouter(
      <>
        <TimeZoneSync />
        <ReviewSession extend={false} />
      </>,
      { path: "/review" },
    );
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    await userEvent.setup().click(await screen.findByRole("button", { name: /Mostrar resposta/ }));
    vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");
    comeBack();

    await waitFor(() => {
      expect(invalidate).toHaveBeenCalledWith({ queryKey: SESSION_KEY, refetchType: "none" });
    });
    await settle();
    expect(sent).toHaveLength(1);
    expect(fetched).toBe(1);

    // A segunda volta encontra a sessão marcada como desatualizada, assim como a rede de volta.
    comeBack();
    await waitFor(() => {
      expect(sent).toHaveLength(2);
    });
    onlineManager.setOnline(false);
    onlineManager.setOnline(true);
    await settle();
    expect(fetched).toBe(1);
    expect(screen.queryByRole("button", { name: /Mostrar resposta/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Good/ })).toBeInTheDocument();
  });

  it("uma falha não aparece, e a volta seguinte tenta de novo", async () => {
    installFakePush();
    serveReports(SAME);
    let calls = 0;
    server.use(
      http.put("/api/v1/time-zone", ({ response }) => {
        calls += 1;
        return response.untyped(new Response(null, { status: 500 }));
      }),
    );
    const { container } = await renderSync();
    await waitFor(() => {
      expect(calls).toBe(1);
    });
    await settle();
    comeBack();

    await waitFor(() => {
      expect(calls).toBe(2);
    });
    expect(container).toHaveTextContent("");
  });

  it("ao sair da conta, aborta o envio e para de ouvir", async () => {
    installFakePush();
    serveReports(SAME);
    const signals: AbortSignal[] = [];
    server.use(
      http.put("/api/v1/time-zone", async ({ request }) => {
        signals.push(request.signal);
        await new Promise(() => undefined);
        return undefined;
      }),
    );
    const { unmount } = await renderSync();
    await waitFor(() => {
      expect(signals).toHaveLength(1);
    });

    unmount();
    comeBack();

    await waitFor(() => {
      expect(signals[0]?.aborted).toBe(true);
    });
    expect(signals).toHaveLength(1);
  });
});
