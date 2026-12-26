import { renderHook } from "@testing-library/react";

import type { AudioPlayer, PlayOptions } from "./audio-player";
import { type AutoplaySettings, useAutoplay, useAutoplayAfterAnswer } from "./useAutoplay";

const TERM = { status: "ready", clip_id: "term" } as const;
const FRONT = { status: "ready", clip_id: "front" } as const;
const GENERATING = { status: "generating", clip_id: null } as const;
const BOTH: AutoplaySettings = { autoplay_term: true, autoplay_sentence: true };

function fakePlayer() {
  const calls: { url: string; options: PlayOptions | undefined }[] = [];
  const unlock = vi.fn();
  const player: AudioPlayer = {
    unlock,
    play: (url, options) => {
      calls.push({ url, options });
      return Promise.resolve();
    },
    stop: () => undefined,
    getNowPlaying: () => null,
    subscribe: () => () => undefined,
  };
  const end = (index: number) => {
    calls[index]?.options?.onEnded?.();
  };
  return { player, unlock, calls, urls: () => calls.map((call) => call.url), end };
}

type Props = Parameters<typeof useAutoplay>[0];

function setup(props: Partial<Props> = {}) {
  const fake = fakePlayer();
  const initialProps: Props = {
    cardKey: "card-1:1",
    revealed: false,
    term: TERM,
    front: FRONT,
    settings: BOTH,
    player: fake.player,
    ...props,
  };
  const hook = renderHook(
    (p: Props) => {
      useAutoplay(p);
    },
    { initialProps },
  );
  return { ...fake, ...hook, initialProps };
}

describe("useAutoplay", () => {
  it("desligado não toca nada", () => {
    const { urls } = setup({ settings: { autoplay_term: false, autoplay_sentence: false } });
    expect(urls()).toEqual([]);
  });

  it("só o termo", () => {
    const { urls, end } = setup({ settings: { autoplay_term: true, autoplay_sentence: false } });
    end(0);
    expect(urls()).toEqual(["/api/v1/audio/term"]);
  });

  it("só a frase", () => {
    const { urls } = setup({ settings: { autoplay_term: false, autoplay_sentence: true } });
    expect(urls()).toEqual(["/api/v1/audio/front"]);
  });

  it("os dois tocam em sequência: a frase depois do fim do termo", () => {
    const { urls, end } = setup();
    expect(urls()).toEqual(["/api/v1/audio/term"]);

    end(0);
    expect(urls()).toEqual(["/api/v1/audio/term", "/api/v1/audio/front"]);
    end(1);
    expect(urls()).toHaveLength(2);
  });

  it("toca sem `onError`: o bloqueio do navegador é ignorado", () => {
    const { calls } = setup();
    expect(calls[0]?.options?.onError).toBeUndefined();
  });

  it("áudio indisponível é pulado", () => {
    const { urls } = setup({ term: GENERATING });
    expect(urls()).toEqual(["/api/v1/audio/front"]);
  });

  it("cartão sem frase toca só o termo", () => {
    const { urls, end } = setup({ front: undefined });
    end(0);
    expect(urls()).toEqual(["/api/v1/audio/term"]);
  });

  it("trocar de cartão cancela a sequência e toca o novo", () => {
    const { urls, end, rerender, initialProps } = setup();

    rerender({
      ...initialProps,
      cardKey: "card-2:1",
      term: { status: "ready", clip_id: "term-2" },
      front: GENERATING,
    });
    end(0); // fim do termo do cartão anterior
    expect(urls()).toEqual(["/api/v1/audio/term", "/api/v1/audio/term-2"]);
  });

  it("revelar o verso não toca de novo", () => {
    const { urls, rerender, initialProps } = setup();
    rerender({ ...initialProps, revealed: true });
    expect(urls()).toEqual(["/api/v1/audio/term"]);
  });

  it("cartão que já aparece revelado não toca", () => {
    const { urls } = setup({ revealed: true });
    expect(urls()).toEqual([]);
  });

  it("espera as configurações carregarem", () => {
    const { urls, rerender, initialProps } = setup({ settings: undefined });
    expect(urls()).toEqual([]);

    rerender({ ...initialProps, settings: BOTH });
    expect(urls()).toEqual(["/api/v1/audio/term"]);

    rerender({ ...initialProps, settings: { ...BOTH } });
    expect(urls()).toHaveLength(1);
  });

  it("sem cartão não toca", () => {
    const { urls } = setup({ cardKey: null });
    expect(urls()).toEqual([]);
  });

  it("com autoplay ligado, libera o áudio no primeiro gesto, uma vez", () => {
    const { unlock } = setup();

    window.dispatchEvent(new Event("touchend"));
    window.dispatchEvent(new KeyboardEvent("keydown", { key: " " }));

    expect(unlock).toHaveBeenCalledOnce();
  });

  it("com autoplay desligado, não mexe no áudio nos gestos", () => {
    const { unlock } = setup({ settings: { autoplay_term: false, autoplay_sentence: false } });

    window.dispatchEvent(new Event("click"));

    expect(unlock).not.toHaveBeenCalled();
  });
});

describe("useAutoplay — modos", () => {
  it("front_only toca só a frase, mesmo com autoplay_term ligado", () => {
    const { urls } = setup({ mode: "front_only" });
    expect(urls()).toEqual(["/api/v1/audio/front"]);
  });

  it("front_only com autoplay_sentence desligado não toca", () => {
    const { urls } = setup({
      mode: "front_only",
      settings: { autoplay_term: true, autoplay_sentence: false },
    });
    expect(urls()).toEqual([]);
  });

  it("none não toca nada", () => {
    const { urls } = setup({ mode: "none" });
    expect(urls()).toEqual([]);
  });
});

describe("useAutoplayAfterAnswer", () => {
  type AfterProps = Parameters<typeof useAutoplayAfterAnswer>[0];

  function setupAfter(props: Partial<AfterProps> = {}) {
    const fake = fakePlayer();
    const initialProps: AfterProps = {
      cardKey: "card-1:1",
      answered: false,
      audio: FRONT,
      settings: BOTH,
      player: fake.player,
      ...props,
    };
    const hook = renderHook(
      (p: AfterProps) => {
        useAutoplayAfterAnswer(p);
      },
      { initialProps },
    );
    return { ...fake, ...hook, initialProps };
  }

  it("não toca antes da resposta; toca a frase quando responde", () => {
    const { urls, rerender, initialProps } = setupAfter();
    expect(urls()).toEqual([]);
    rerender({ ...initialProps, answered: true });
    expect(urls()).toEqual(["/api/v1/audio/front"]);
  });

  it("toca uma vez por cartão", () => {
    const { urls, rerender, initialProps } = setupAfter({ answered: true });
    rerender({ ...initialProps, answered: true, settings: { ...BOTH } });
    expect(urls()).toHaveLength(1);
  });

  it("toca de novo em outro cartão", () => {
    const { urls, rerender, initialProps } = setupAfter({ answered: true });
    rerender({ ...initialProps, answered: false, cardKey: "card-2:1" });
    rerender({ ...initialProps, answered: true, cardKey: "card-2:1" });
    expect(urls()).toHaveLength(2);
  });

  it("só com autoplay_sentence ligado", () => {
    const { urls } = setupAfter({
      answered: true,
      settings: { autoplay_term: true, autoplay_sentence: false },
    });
    expect(urls()).toEqual([]);
  });

  it("espera o efeito sonoro terminar", async () => {
    let finish: () => void = () => undefined;
    const effect = new Promise<void>((resolve) => (finish = resolve));
    const { urls } = setupAfter({ answered: true, effectDone: () => effect });
    expect(urls()).toEqual([]);

    finish();
    await effect;
    expect(urls()).toEqual(["/api/v1/audio/front"]);
  });

  it("trocar de cartão durante o efeito cancela a frase", async () => {
    let finish: () => void = () => undefined;
    const effect = new Promise<void>((resolve) => (finish = resolve));
    const { urls, rerender, initialProps } = setupAfter({
      answered: true,
      effectDone: () => effect,
    });
    rerender({ ...initialProps, answered: false, cardKey: "card-2:1" });

    finish();
    await effect;
    expect(urls()).toEqual([]);
  });
});
