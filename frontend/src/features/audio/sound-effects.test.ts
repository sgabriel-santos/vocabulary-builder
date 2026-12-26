import { createSoundEffects } from "./sound-effects";

function fakeContext(duration = 0.05) {
  const gains: number[] = [];
  const start = vi.fn();
  const context = {
    state: "running",
    destination: {},
    resume: vi.fn(() => Promise.resolve()),
    decodeAudioData: vi.fn(() => Promise.resolve({ duration })),
    createBufferSource: () => ({ buffer: null, connect: (node: unknown) => node, start }),
    createGain: () => {
      const gain = { value: 1 };
      return {
        gain,
        connect: () => {
          gains.push(gain.value);
        },
      };
    },
  };
  return { context: context as unknown as AudioContext, raw: context, start, gains };
}

describe("soundEffects", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    fetchMock.mockReset();
    fetchMock.mockImplementation(() => Promise.resolve(new Response(new Uint8Array([1]))));
    vi.stubGlobal("fetch", fetchMock);
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("toca o efeito e avisa quando termina", async () => {
    const { context, start } = fakeContext();
    const effects = createSoundEffects({ createContext: () => context, isSpeaking: () => false });
    expect(effects.whenDone()).toBeNull();

    effects.play("correct1");
    await effects.whenDone();

    expect(start).toHaveBeenCalledOnce();
    expect(effects.whenDone()).toBeNull();
  });

  it("toca mais baixo enquanto a pronúncia toca", async () => {
    const { context, gains } = fakeContext();
    let speaking = false;
    const effects = createSoundEffects({
      createContext: () => context,
      isSpeaking: () => speaking,
    });

    effects.play("wrong");
    await effects.whenDone();
    speaking = true;
    effects.play("wrong");
    await effects.whenDone();

    expect(gains[0]).toBe(1);
    expect(gains[1]).toBeLessThan(1);
  });

  it("o primeiro gesto adianta todos os arquivos, baixados uma vez só", async () => {
    const { context } = fakeContext();
    const effects = createSoundEffects({ createContext: () => context, isSpeaking: () => false });

    effects.unlock();
    effects.play("goal");
    await effects.whenDone();

    expect(fetchMock).toHaveBeenCalledTimes(8);
  });

  it("falha de rede é silenciosa e a próxima tentativa baixa de novo", async () => {
    const { context, start } = fakeContext();
    const effects = createSoundEffects({ createContext: () => context, isSpeaking: () => false });
    fetchMock.mockRejectedValueOnce(new TypeError("network"));

    effects.play("close");
    await effects.whenDone();
    expect(start).not.toHaveBeenCalled();

    effects.play("close");
    await effects.whenDone();
    expect(start).toHaveBeenCalledOnce();
  });

  it("áudio bloqueado pelo navegador desiste em vez de tocar atrasado", async () => {
    const { context, raw, start } = fakeContext();
    raw.state = "suspended";
    raw.resume.mockReturnValue(new Promise(() => undefined));
    const effects = createSoundEffects({ createContext: () => context, isSpeaking: () => false });

    effects.play("correct1");
    await effects.whenDone();

    expect(start).not.toHaveBeenCalled();
  });

  it("sem suporte a Web Audio não faz nada", () => {
    const effects = createSoundEffects({ createContext: () => null });
    effects.unlock();
    effects.play("finish");
    expect(effects.whenDone()).toBeNull();
  });
});
