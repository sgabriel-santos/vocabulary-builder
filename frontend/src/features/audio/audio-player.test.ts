import { createAudioPlayer } from "./audio-player";

function setup() {
  const element = document.createElement("audio");
  const play = vi.spyOn(element, "play").mockResolvedValue(undefined);
  const pause = vi.spyOn(element, "pause").mockReturnValue(undefined);
  const player = createAudioPlayer(() => element);
  return { element, play, pause, player };
}

describe("audioPlayer", () => {
  it("toca a URL na velocidade normal", async () => {
    const { element, play, player } = setup();

    await player.play("/api/v1/audio/a");

    expect(element.src).toContain("/api/v1/audio/a");
    expect(element.playbackRate).toBe(1);
    expect(play).toHaveBeenCalledOnce();
    expect(player.getNowPlaying()).toEqual({ url: "/api/v1/audio/a", rate: 1 });
  });

  it("devagar usa 0,75× preservando o tom", async () => {
    const { element, player } = setup();

    await player.play("/api/v1/audio/a", { rate: 0.75 });

    expect(element.playbackRate).toBe(0.75);
    expect(element.defaultPlaybackRate).toBe(0.75);
    expect(element.preservesPitch).toBe(true);
  });

  it("tocar outro interrompe o atual, sem avisar o fim do anterior", async () => {
    const { element, pause, player } = setup();
    const firstEnded = vi.fn();
    await player.play("/api/v1/audio/a", { onEnded: firstEnded });

    await player.play("/api/v1/audio/b");
    element.dispatchEvent(new Event("ended"));

    expect(pause).toHaveBeenCalled();
    expect(element.src).toContain("/api/v1/audio/b");
    expect(firstEnded).not.toHaveBeenCalled();
  });

  it("tocar de novo recomeça do início", async () => {
    const { element, play, player } = setup();
    await player.play("/api/v1/audio/a");
    element.currentTime = 1.5;

    await player.play("/api/v1/audio/a");

    expect(element.currentTime).toBe(0);
    expect(play).toHaveBeenCalledTimes(2);
  });

  it("ao terminar avisa e limpa o que está tocando", async () => {
    const { element, player } = setup();
    const onEnded = vi.fn();
    const listener = vi.fn();
    player.subscribe(listener);
    await player.play("/api/v1/audio/a", { onEnded });

    element.onended?.(new Event("ended"));

    expect(onEnded).toHaveBeenCalledOnce();
    expect(player.getNowPlaying()).toBeNull();
    expect(listener).toHaveBeenCalledTimes(2);
  });

  it("play() rejeitado chama onError uma vez", async () => {
    const { element, play, player } = setup();
    play.mockRejectedValueOnce(new DOMException("blocked", "NotAllowedError"));
    const onError = vi.fn();

    await player.play("/api/v1/audio/a", { onError });
    element.onerror?.(new Event("error"));

    expect(onError).toHaveBeenCalledOnce();
    expect(player.getNowPlaying()).toBeNull();
  });

  it("erro de carga avisa; interrupção por outro áudio não", async () => {
    const { element, play, player } = setup();
    const onError = vi.fn();
    let rejectFirst: (reason: unknown) => void = () => undefined;
    play.mockImplementationOnce(
      () =>
        new Promise((_, reject) => {
          rejectFirst = reject;
        }),
    );

    const first = player.play("/api/v1/audio/a", { onError });
    await player.play("/api/v1/audio/b", { onError });
    rejectFirst(new DOMException("interrupted", "AbortError"));
    await first;
    expect(onError).not.toHaveBeenCalled();

    element.onerror?.(new Event("error"));
    expect(onError).toHaveBeenCalledOnce();
  });

  it("stop pausa e limpa o que está tocando", async () => {
    const { pause, player } = setup();
    await player.play("/api/v1/audio/a");

    player.stop();

    expect(pause).toHaveBeenCalled();
    expect(player.getNowPlaying()).toBeNull();
  });

  describe("unlock (autoplay no iOS)", () => {
    it("toca um silêncio e pausa, só uma vez", async () => {
      const { element, play, pause, player } = setup();

      player.unlock();
      await vi.waitFor(() => {
        expect(pause).toHaveBeenCalled();
      });
      player.unlock();

      expect(element.src).toMatch(/^data:audio\/wav/);
      expect(play).toHaveBeenCalledOnce();
      expect(player.getNowPlaying()).toBeNull();
    });

    it("não interrompe o que está tocando", async () => {
      const { element, play, player } = setup();
      await player.play("/api/v1/audio/a");

      player.unlock();

      expect(element.src).toContain("/api/v1/audio/a");
      expect(play).toHaveBeenCalledOnce();
    });

    it("um áudio pedido logo depois não é pausado pelo desbloqueio", async () => {
      const { pause, player } = setup();

      player.unlock();
      await player.play("/api/v1/audio/a");
      await Promise.resolve();

      // Só o `stop()` do `play` pausa; o fim do silêncio não pausa o áudio novo.
      expect(pause).toHaveBeenCalledOnce();
      expect(player.getNowPlaying()).toEqual({ url: "/api/v1/audio/a", rate: 1 });
    });

    it("recusado (fora de um gesto), tenta de novo no próximo", async () => {
      const { play, player } = setup();
      play.mockRejectedValueOnce(new DOMException("blocked", "NotAllowedError"));

      player.unlock();
      await Promise.resolve();
      await Promise.resolve();
      player.unlock();

      expect(play).toHaveBeenCalledTimes(2);
    });
  });
});
