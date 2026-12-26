import closeUrl from "@/assets/sounds/close.mp3";
import correct1Url from "@/assets/sounds/correct-1.mp3";
import correct2Url from "@/assets/sounds/correct-2.mp3";
import correct3Url from "@/assets/sounds/correct-3.mp3";
import finishUrl from "@/assets/sounds/finish.mp3";
import goalUrl from "@/assets/sounds/goal.mp3";
import gradedUrl from "@/assets/sounds/graded.mp3";
import wrongUrl from "@/assets/sounds/wrong.mp3";

import { audioPlayer } from "./audio-player";

const SOUNDS = {
  correct1: correct1Url,
  correct2: correct2Url,
  correct3: correct3Url,
  close: closeUrl,
  wrong: wrongUrl,
  graded: gradedUrl,
  goal: goalUrl,
  finish: finishUrl,
};

export type SoundEffect = keyof typeof SOUNDS;

/** Depois disso o som já não acompanha a resposta: melhor não tocar. */
const START_LIMIT_MS = 400;
/** Volume do efeito enquanto a pronúncia toca, para não cobrir a voz. */
const UNDER_SPEECH_GAIN = 0.4;

const wait = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/**
 * Efeitos num canal próprio (Web Audio): tocar um não interrompe a pronúncia, que fica no
 * `audioPlayer`. Qualquer falha (sem suporte, bloqueio, rede) é silenciosa.
 */
export function createSoundEffects({
  createContext = () => (typeof AudioContext === "undefined" ? null : new AudioContext()),
  isSpeaking = () => audioPlayer.getNowPlaying() !== null,
}: {
  createContext?: () => AudioContext | null;
  isSpeaking?: () => boolean;
} = {}) {
  let context: AudioContext | null | undefined;
  const buffers = new Map<SoundEffect, Promise<AudioBuffer>>();
  let playing: Promise<void> | null = null;

  function load(ctx: AudioContext, effect: SoundEffect): Promise<AudioBuffer> {
    const cached = buffers.get(effect);
    if (cached) return cached;
    const buffer = fetch(SOUNDS[effect])
      .then((response) => {
        if (!response.ok) throw new Error(`sound ${effect}: ${String(response.status)}`);
        return response.arrayBuffer();
      })
      .then((bytes) => ctx.decodeAudioData(bytes));
    buffers.set(effect, buffer);
    buffer.catch(() => buffers.delete(effect));
    return buffer;
  }

  async function ready(ctx: AudioContext, effect: SoundEffect) {
    const [buffer] = await Promise.all([
      load(ctx, effect),
      ctx.state === "running" ? undefined : ctx.resume(),
    ]);
    return buffer;
  }

  async function start(ctx: AudioContext, effect: SoundEffect): Promise<void> {
    const buffer = await Promise.race([ready(ctx, effect), wait(START_LIMIT_MS)]);
    if (!buffer) return;
    const source = ctx.createBufferSource();
    const gain = ctx.createGain();
    source.buffer = buffer;
    gain.gain.value = isSpeaking() ? UNDER_SPEECH_GAIN : 1;
    source.connect(gain).connect(ctx.destination);
    source.start();
    // Por tempo, e não por `onended`: com o contexto suspenso o evento não chega.
    await wait(buffer.duration * 1000);
  }

  return {
    /** Chamar num gesto: os navegadores só liberam o áudio assim. Também adianta os arquivos. */
    unlock() {
      context ??= createContext();
      if (!context) return;
      const ctx = context;
      ctx.resume().catch(() => undefined);
      for (const effect of Object.keys(SOUNDS) as SoundEffect[]) {
        load(ctx, effect).catch(() => undefined);
      }
    },
    play(effect: SoundEffect) {
      context ??= createContext();
      if (!context) return;
      const current = start(context, effect)
        .catch(() => undefined)
        .finally(() => {
          if (playing === current) playing = null;
        });
      playing = current;
    },
    /** Termina com o efeito em andamento; `null` quando não há nenhum. */
    whenDone: (): Promise<void> | null => playing,
  };
}

export type SoundEffects = ReturnType<typeof createSoundEffects>;

export const soundEffects = createSoundEffects();
