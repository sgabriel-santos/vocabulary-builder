import { type QueryKey } from "@tanstack/react-query";
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";

import { useMergeTerm, useReprocessFailed } from "@/features/enrichment/useEnrichmentMutations";
import { useSubmitAttempt } from "@/features/practice/useSubmitAttempt";
import { CARD_ID, reviewCard, session, TERM_ID } from "@/features/review/test-data";
import { useReviewSession } from "@/features/review/useReviewSession";
import { useSuspendTerm } from "@/features/review/useSuspendTerm";
import { SettingsForm } from "@/features/settings/SettingsForm";
import { BulkImport } from "@/features/terms/BulkImport";
import { useCaptureTerm } from "@/features/terms/useCaptureTerm";
import { useDeleteTerm, useUpdateTerm } from "@/features/terms/useTermMutations";
import { defaultSettings, http as apiHttp } from "@/test/handlers";
import { renderWithRouter } from "@/test/render";
import { server } from "@/test/server";

const KEYS = {
  progress: ["get", "/api/v1/progress"],
  calendar: ["get", "/api/v1/progress/calendar", { params: { query: { month: "2026-12" } } }],
  list: ["get", "/api/v1/terms", { params: { query: {} } }],
  counts: ["get", "/api/v1/terms/counts"],
  extended: ["get", "/api/v1/review/session", { params: { query: { extend: true } } }],
} satisfies Record<string, QueryKey>;

type Name = keyof typeof KEYS;

/** Monta o hook num router e semeia o cache com consultas sem tela, para ver o que é invalidado. */
async function mount<T>(useHook: () => T) {
  const result: { current: T | undefined } = { current: undefined };
  function Probe() {
    result.current = useHook();
    return null;
  }
  const cache = await mountUi(<Probe />);
  return { ...cache, hook: () => result.current as T };
}

async function mountUi(ui: ReactNode) {
  const { queryClient } = await renderWithRouter(<>{ui}</>);
  // setQueryData também zera `isInvalidated`: semear de novo separa uma mutação da seguinte.
  function seed() {
    for (const key of Object.values(KEYS)) queryClient.setQueryData(key, {});
  }
  seed();
  return {
    seed,
    invalidated: () =>
      (Object.keys(KEYS) as Name[]).filter(
        (name) => queryClient.getQueryState(KEYS[name])?.isInvalidated,
      ),
  };
}

/** Os corpos não importam aqui: só o sucesso da mutação. */
function succeed(method: "post" | "put" | "patch" | "delete", path: string, body: object = {}) {
  server.use(
    http[method](`http://localhost:5173${path}`, () =>
      method === "delete" ? new HttpResponse(null, { status: 204 }) : HttpResponse.json(body),
    ),
  );
}

const PATH = { params: { path: { term_id: TERM_ID } } };

describe("invalidações", () => {
  it("nota e desfazer: progresso, calendário, contagens, lista e outras sessões", async () => {
    const data = session(reviewCard());
    server.use(apiHttp.get("/api/v1/review/session", ({ response }) => response(200).json(data)));
    succeed("post", "/api/v1/cards/:id/reviews", { review_id: "r1", session: data });
    succeed("post", "/api/v1/reviews/:id/undo", data);
    const probe = await mount(() => useReviewSession(false));
    await waitFor(() => {
      expect(probe.hook().card).not.toBeNull();
    });

    act(() => {
      probe.hook().reveal();
    });
    act(() => {
      probe.hook().submit("good");
    });

    const all: Name[] = ["progress", "calendar", "list", "counts", "extended"];
    await waitFor(() => {
      expect(probe.invalidated()).toEqual(all);
    });
    expect(probe.hook().canUndo).toBe(true);
    await waitFor(() => {
      expect(probe.hook().submitting).toBe(false);
    });

    act(() => {
      probe.seed();
    });
    expect(probe.invalidated()).toEqual([]);
    act(() => {
      probe.hook().undo();
    });

    await waitFor(() => {
      expect(probe.invalidated()).toEqual(all);
    });
    await waitFor(() => {
      expect(probe.hook().canUndo).toBe(false);
    });
  });

  it("suspender: sessão, lista e contagens", async () => {
    server.use(
      apiHttp.get("/api/v1/review/session", ({ response }) =>
        response(200).json(session(reviewCard())),
      ),
    );
    succeed("patch", "/api/v1/cards/:id");
    const probe = await mount(() => useReviewSession(false));
    await waitFor(() => {
      expect(probe.hook().card).not.toBeNull();
    });

    act(() => {
      probe.hook().suspend();
    });

    await waitFor(() => {
      expect(probe.invalidated()).toEqual(["list", "counts", "extended"]);
    });
  });

  it("tentativa avaliada: progresso e calendário", async () => {
    succeed("post", "/api/v1/practice/attempts");
    const probe = await mount(useSubmitAttempt);

    await act(() => probe.hook().mutateAsync({ body: {} as never }));

    expect(probe.invalidated()).toEqual(["progress", "calendar"]);
  });

  it("capturar, editar e reprocessar: lista e contagens", async () => {
    succeed("post", "/api/v1/terms", { term: { id: TERM_ID } });
    succeed("patch", "/api/v1/terms/:id");
    succeed("post", "/api/v1/terms/reprocess-failed");
    for (const run of [
      async () => {
        const probe = await mount(useCaptureTerm);
        await act(() => probe.hook().mutateAsync({ body: { term: "word" } }));
        return probe;
      },
      async () => {
        const probe = await mount(() => useUpdateTerm(TERM_ID));
        await act(() => probe.hook().mutateAsync({ ...PATH, body: { term: "word" } }));
        return probe;
      },
      async () => {
        const probe = await mount(useReprocessFailed);
        await act(() => probe.hook().mutateAsync({}));
        return probe;
      },
    ]) {
      const probe = await run();
      expect(probe.invalidated()).toEqual(["list", "counts"]);
    }
  });

  it("importar: lista e contagens", async () => {
    const line = {
      line: 1,
      term: "give up",
      context: null,
      status: "new",
      reason: null,
      duplicate_in_batch: false,
    };
    succeed("post", "/api/v1/terms/bulk/preview", {
      lines: [line],
      totals: { new: 1, existing: 0, invalid: 0 },
      source_url: null,
      language: "en",
    });
    succeed("post", "/api/v1/terms/bulk", {
      terms_created: 1,
      occurrences_added: 0,
      lines_ignored: 0,
      language: "en",
    });
    const cache = await mountUi(<BulkImport />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Termos, um por linha"), "give up");
    await user.click(screen.getByRole("button", { name: "Pré-visualizar 1 termo" }));
    const confirm = await screen.findByRole("button", { name: "Importar 1 termo" });
    expect(cache.invalidated()).toEqual([]);

    await user.click(confirm);

    await waitFor(() => {
      expect(cache.invalidated()).toEqual(["list", "counts"]);
    });
  });

  it("suspender pelo detalhe do termo: sessão, lista e contagens", async () => {
    const review = {
      card_id: CARD_ID,
      version: 1,
      mastery: "review" as const,
      strength: 3,
      suspended: false,
      lapses: 0,
      due_in_days: 2,
    };
    succeed("patch", "/api/v1/cards/:id", { ...review, suspended: true });
    const probe = await mount(() => useSuspendTerm(TERM_ID));

    act(() => {
      probe.hook().toggle(review);
    });

    await waitFor(() => {
      expect(probe.invalidated()).toEqual(["list", "counts", "extended"]);
    });
  });

  it("salvar configurações: sessão, lista e contagens", async () => {
    succeed("put", "/api/v1/settings", defaultSettings());
    const cache = await mountUi(<SettingsForm />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("radio", { name: "C1" }));
    await user.click(screen.getByRole("button", { name: "Salvar" }));

    await waitFor(() => {
      expect(cache.invalidated()).toEqual(["list", "counts", "extended"]);
    });
  });

  it("excluir: também a sessão", async () => {
    succeed("delete", "/api/v1/terms/:id");
    const probe = await mount(() => useDeleteTerm(TERM_ID));

    await act(() => probe.hook().mutateAsync(PATH));

    expect(probe.invalidated()).toEqual(["list", "counts", "extended"]);
  });

  it("fundir: também a sessão", async () => {
    succeed("post", "/api/v1/terms/:id/merge", { id: "33333333-3333-4333-8333-333333333333" });
    const probe = await mount(() => useMergeTerm(TERM_ID));

    await act(() => probe.hook().mutateAsync({ ...PATH, body: {} as never }));

    expect(probe.invalidated()).toEqual(["list", "counts", "extended"]);
  });
});
