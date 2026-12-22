import { type QueryKey } from "@tanstack/react-query";
import { act, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { useMergeTerm, useReprocessFailed } from "@/features/enrichment/useEnrichmentMutations";
import { useSubmitAttempt } from "@/features/practice/useSubmitAttempt";
import { reviewCard, session, TERM_ID } from "@/features/review/test-data";
import { useReviewSession } from "@/features/review/useReviewSession";
import { useCaptureTerm } from "@/features/terms/useCaptureTerm";
import { useDeleteTerm, useUpdateTerm } from "@/features/terms/useTermMutations";
import { http as apiHttp } from "@/test/handlers";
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
  const { queryClient } = await renderWithRouter(<Probe />);
  // setQueryData também zera `isInvalidated`: semear de novo separa uma mutação da seguinte.
  function seed() {
    for (const key of Object.values(KEYS)) queryClient.setQueryData(key, {});
  }
  seed();
  return {
    seed,
    hook: () => result.current as T,
    invalidated: () =>
      (Object.keys(KEYS) as Name[]).filter(
        (name) => queryClient.getQueryState(KEYS[name])?.isInvalidated,
      ),
  };
}

/** Os corpos não importam aqui: só o sucesso da mutação. */
function succeed(method: "post" | "patch" | "delete", path: string, body: object = {}) {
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
