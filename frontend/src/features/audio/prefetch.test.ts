import type { Mock } from "vitest";

import { prefetchAudio, resetPrefetchedAudio } from "./prefetch";

describe("prefetchAudio", () => {
  let fetchMock: Mock<typeof fetch>;

  beforeEach(() => {
    resetPrefetchedAudio();
    fetchMock = vi.fn<typeof fetch>(() => Promise.resolve(new Response("mp3")));
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function requests() {
    return fetchMock.mock.calls.map(([input]) => {
      const request = input as Request;
      return [new URL(request.url).pathname, request.credentials];
    });
  }

  it("busca só os áudios prontos, com a sessão", () => {
    prefetchAudio([
      { status: "ready", clip_id: "a" },
      { status: "generating", clip_id: "b" },
      { status: "generating", clip_id: null },
      { status: "failed", clip_id: "c" },
      null,
      undefined,
    ]);

    expect(fetchMock).toHaveBeenCalledOnce();
    expect(requests()).toEqual([["/api/v1/audio/a", "same-origin"]]);
  });

  it("busca cada URL uma vez só", () => {
    prefetchAudio([{ status: "ready", clip_id: "a" }]);
    prefetchAudio([
      { status: "ready", clip_id: "a" },
      { status: "ready", clip_id: "b" },
    ]);

    expect(requests().map(([path]) => path)).toEqual(["/api/v1/audio/a", "/api/v1/audio/b"]);
  });

  it("ignora erros e tenta de novo numa próxima chamada", async () => {
    fetchMock.mockImplementationOnce(() => Promise.reject(new TypeError("offline")));

    prefetchAudio([{ status: "ready", clip_id: "a" }]);
    await vi.waitFor(() => {
      prefetchAudio([{ status: "ready", clip_id: "a" }]);
      expect(fetchMock).toHaveBeenCalledTimes(2);
    });
  });
});
