import { useEffect, useEffectEvent } from "react";

import type { components } from "@/api/schema";

import { type AudioPlayer, audioPlayer } from "./audio-player";
import { audioUrl } from "./audio-url";

type AudioRef = components["schemas"]["AudioRefOut"];

export interface AutoplaySettings {
  autoplay_term: boolean;
  autoplay_sentence: boolean;
}

interface AutoplayOptions {
  /** Muda quando outro cartão (ou o mesmo em outra versão) aparece; `null` sem cartão. */
  cardKey: string | null;
  revealed: boolean;
  term: AudioRef | null | undefined;
  front: AudioRef | null | undefined;
  /** `undefined` enquanto as configurações carregam. */
  settings: AutoplaySettings | undefined;
  player?: AudioPlayer;
}

// Eventos que contam como gesto do usuário para liberar mídia nos navegadores.
const UNLOCK_EVENTS = ["touchend", "click", "keydown"] as const;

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
  term,
  front,
  settings,
  player = audioPlayer,
}: AutoplayOptions) {
  const settingsLoaded = settings !== undefined;
  const wantsAutoplay =
    settings !== undefined && (settings.autoplay_term || settings.autoplay_sentence);

  // Libera o elemento de áudio no primeiro gesto, para o autoplay dos cartões seguintes (iOS).
  useEffect(() => {
    if (!wantsAutoplay) return;
    function handle() {
      player.unlock();
      remove();
    }
    function remove() {
      for (const type of UNLOCK_EVENTS) window.removeEventListener(type, handle, true);
    }
    for (const type of UNLOCK_EVENTS) window.addEventListener(type, handle, true);
    return remove;
  }, [wantsAutoplay, player]);

  // Lê o estado atual sem que mudanças nele (revelar, recarregar configurações) toquem de novo.
  const start = useEffectEvent((isCancelled: () => boolean) => {
    if (revealed || !settings) return;
    const queue = [
      settings.autoplay_term ? readyUrl(term) : undefined,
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
    playAt(0);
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
