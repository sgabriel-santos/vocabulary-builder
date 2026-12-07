export const NORMAL_RATE = 1;
export const SLOW_RATE = 0.75;

export interface PlayOptions {
  rate?: number;
  onEnded?: () => void;
  /** Falha ao carregar ou tocar; não é chamado quando outro áudio interrompe este. */
  onError?: () => void;
}

export interface NowPlaying {
  url: string;
  rate: number;
}

type Listener = () => void;

// 10 ms de silêncio (WAV 8 kHz, 8 bits): só para o `play()` do desbloqueio ter o que tocar.
const SILENT_WAV =
  "data:audio/wav;base64,UklGRnQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YVAAAACAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgA==";

/** Um único elemento de áudio para o app inteiro: começar um áudio interrompe o atual (RF-005). */
export function createAudioPlayer(createElement: () => HTMLAudioElement = () => new Audio()) {
  let element: HTMLAudioElement | undefined;
  let nowPlaying: NowPlaying | null = null;
  // Cada reprodução tem um número; eventos de uma reprodução já substituída são ignorados.
  let generation = 0;
  let unlocked = false;
  const listeners = new Set<Listener>();

  function setNowPlaying(value: NowPlaying | null) {
    nowPlaying = value;
    for (const listener of listeners) listener();
  }

  function getElement(): HTMLAudioElement {
    element ??= createElement();
    return element;
  }

  function stop() {
    generation += 1;
    element?.pause();
    if (element) {
      element.onended = null;
      element.onerror = null;
    }
    if (nowPlaying) setNowPlaying(null);
  }

  async function play(url: string, options: PlayOptions = {}): Promise<void> {
    stop();
    const current = generation;
    const rate = options.rate ?? NORMAL_RATE;
    const el = getElement();
    const isCurrent = () => current === generation;
    const fail = () => {
      if (!isCurrent()) return;
      // O `error` do elemento e a rejeição do `play()` podem chegar juntos: avisa uma vez só.
      generation += 1;
      setNowPlaying(null);
      options.onError?.();
    };

    el.onended = () => {
      if (!isCurrent()) return;
      setNowPlaying(null);
      options.onEnded?.();
    };
    el.onerror = fail;
    el.src = url;
    // Trocar o `src` recarrega o elemento, que volta ao `defaultPlaybackRate`.
    el.defaultPlaybackRate = rate;
    el.playbackRate = rate;
    el.preservesPitch = true;
    el.currentTime = 0;
    setNowPlaying({ url, rate });
    try {
      await el.play();
    } catch {
      fail();
    }
  }

  /**
   * O Safari do iOS só deixa um elemento tocar sem gesto (autoplay, RF-010) depois de um `play()`
   * dele dentro de um gesto. Chamado num toque ou tecla, toca um silêncio uma vez.
   */
  function unlock() {
    if (unlocked) return;
    unlocked = true;
    // Já tocando: o `play()` foi num gesto ou foi aceito, o elemento está liberado.
    if (nowPlaying) return;
    stop();
    const current = generation;
    const el = getElement();
    el.src = SILENT_WAV;
    el.play().then(
      () => {
        if (current === generation) el.pause();
      },
      () => {
        unlocked = false;
      },
    );
  }

  return {
    play,
    stop,
    unlock,
    getNowPlaying: (): NowPlaying | null => nowPlaying,
    subscribe: (listener: Listener): (() => void) => {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
  };
}

export type AudioPlayer = ReturnType<typeof createAudioPlayer>;

export const audioPlayer = createAudioPlayer();
