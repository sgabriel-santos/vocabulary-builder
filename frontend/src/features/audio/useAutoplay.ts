import { useEffect, useEffectEvent, useRef } from "react";

import type { components } from "@/api/schema";

import { type AudioPlayer, audioPlayer } from "./audio-player";
import { audioUrl } from "./audio-url";
import { soundEffects } from "./sound-effects";

type AudioRef = components["schemas"]["AudioRefOut"];

export interface AutoplaySettings {
  autoplay_term: boolean;
  autoplay_sentence: boolean;
}

/** O que a frente toca: reconhecimento e múltipla escolha, só a frase (escuta) ou nada (lacuna). */
export type AutoplayMode = "term_and_front" | "front_only" | "none";

interface AutoplayOptions {
  /** Muda quando outro cartão (ou o mesmo em outra versão) aparece; `null` sem cartão. */
  cardKey: string | null;
  revealed: boolean;
  /** Padrão: `term_and_front`. */
  mode?: AutoplayMode;
  term: AudioRef | null | undefined;
  front: AudioRef | null | undefined;
  /** `undefined` enquanto as configurações carregam. */
  settings: AutoplaySettings | undefined;
  player?: AudioPlayer;
  effectDone?: () => Promise<void> | null;
}

// Eventos que contam como gesto do usuário para liberar mídia nos navegadores.
const UNLOCK_EVENTS = ["touchend", "click", "keydown"] as const;

/** Chama `callback` no primeiro gesto; devolve a limpeza. */
export function onFirstGesture(callback: () => void): () => void {
  function handle() {
    remove();
    callback();
  }
  function remove() {
    for (const type of UNLOCK_EVENTS) window.removeEventListener(type, handle, true);
  }
  for (const type of UNLOCK_EVENTS) window.addEventListener(type, handle, true);
  return remove;
}

/** A voz espera o efeito sonoro em andamento, para um não cobrir o outro. */
function afterEffect(play: () => void, effectDone: () => Promise<void> | null) {
  const pending = effectDone();
  if (pending) void pending.then(play);
  else play();
}

function readyUrl(audio: AudioRef | null | undefined): string | undefined {
  if (audio?.status !== "ready" || audio.clip_id === null) return undefined;
  return audioUrl(audio.clip_id);
}

/**
 * RF-010: quando a frente aparece, toca o termo e, ao terminar, a frase, conforme as
 * configurações; áudio indisponível é pulado. Sem `onError`: o bloqueio de autoplay do navegador
 * rejeita o `play()` e nada muda. Trocar de cartão cancela a sequência.
 */
export function useAutoplay({
  cardKey,
  revealed,
  mode = "term_and_front",
  term,
  front,
  settings,
  player = audioPlayer,
  effectDone = soundEffects.whenDone,
}: AutoplayOptions) {
  const settingsLoaded = settings !== undefined;
  const wantsAutoplay =
    settings !== undefined && (settings.autoplay_term || settings.autoplay_sentence);

  // Libera o elemento de áudio no primeiro gesto, para o autoplay dos cartões seguintes (iOS).
  useEffect(() => {
    if (!wantsAutoplay) return;
    return onFirstGesture(() => {
      player.unlock();
    });
  }, [wantsAutoplay, player]);

  // Lê o estado atual sem que mudanças nele (revelar, recarregar configurações) toquem de novo.
  const start = useEffectEvent((isCancelled: () => boolean) => {
    if (revealed || !settings || mode === "none") return;
    const queue = [
      mode === "term_and_front" && settings.autoplay_term ? readyUrl(term) : undefined,
      settings.autoplay_sentence ? readyUrl(front) : undefined,
    ].filter((url) => url !== undefined);

    const playAt = (index: number) => {
      const url = queue[index];
      if (url === undefined || isCancelled()) return;
      void player.play(url, {
        onEnded: () => {
          playAt(index + 1);
        },
      });
    };
    if (queue.length === 0) return;
    afterEffect(() => {
      // Durante a espera o usuário pode ter tocado um áudio: não interrompe.
      if (!isCancelled() && player.getNowPlaying() === null) playAt(0);
    }, effectDone);
  });

  useEffect(() => {
    if (cardKey === null || !settingsLoaded) return;
    let cancelled = false;
    start(() => cancelled);
    return () => {
      cancelled = true;
    };
  }, [cardKey, settingsLoaded]);
}

interface AutoplayAfterAnswerOptions {
  cardKey: string | null;
  answered: boolean;
  audio: AudioRef | null | undefined;
  settings: AutoplaySettings | undefined;
  player?: AudioPlayer;
  effectDone?: () => Promise<void> | null;
}

/** RF-011: ao responder a lacuna, toca a frase completa (uma vez por cartão), se `autoplay_sentence`. */
export function useAutoplayAfterAnswer({
  cardKey,
  answered,
  audio,
  settings,
  player = audioPlayer,
  effectDone = soundEffects.whenDone,
}: AutoplayAfterAnswerOptions) {
  const playedFor = useRef<string | null>(null);
  const shownKey = useRef<string | null>(null);
  const url = readyUrl(audio);
  const enabled = settings?.autoplay_sentence === true;

  useEffect(() => {
    shownKey.current = cardKey;
    return () => {
      shownKey.current = null;
    };
  }, [cardKey]);

  useEffect(() => {
    if (cardKey === null || !answered || !enabled || url === undefined) return;
    if (playedFor.current === cardKey) return;
    playedFor.current = cardKey;
    afterEffect(() => {
      if (shownKey.current === cardKey && player.getNowPlaying() === null) void player.play(url);
    }, effectDone);
  }, [cardKey, answered, enabled, url, player, effectDone]);
}
