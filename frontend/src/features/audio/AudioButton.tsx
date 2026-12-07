import { Turtle, Volume2 } from "lucide-react";
import { useSyncExternalStore, type MouseEvent } from "react";
import { toast } from "sonner";

import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";

import { audioPlayer, NORMAL_RATE, SLOW_RATE } from "./audio-player";
import { audioUrl } from "./audio-url";

type AudioRef = components["schemas"]["AudioRefOut"];

export const AUDIO_GENERATING_MESSAGE = "Áudio sendo gerado";
export const AUDIO_FAILED_MESSAGE = "Não foi possível gerar o áudio";
export const AUDIO_PLAY_ERROR_MESSAGE = "Não foi possível tocar o áudio.";

interface AudioButtonProps {
  /** `null`: texto sem áudio (termo sem enriquecimento); o botão não aparece. */
  audio: AudioRef | null;
  /** Texto falado, para o rótulo acessível ("Ouvir: give up"). */
  label: string;
  variant: "term" | "sentence";
  /** Mesmo áudio a 0,75× (RF-008). */
  slow?: boolean;
}

function unavailableReason(audio: AudioRef): string | undefined {
  if (audio.status === "generating") return AUDIO_GENERATING_MESSAGE;
  if (audio.status === "failed") return AUDIO_FAILED_MESSAGE;
  if (audio.clip_id === null) return AUDIO_GENERATING_MESSAGE;
  return undefined;
}

/**
 * RF-005: disponível toca (de novo, recomeça); gerando e falhou ficam desativados com o motivo.
 * `aria-disabled` em vez de `disabled`: o `disabled` tira o clique e o hover (sem `title` no
 * desktop, e no celular o `title` nunca aparece), então o toque mostra o motivo num toast.
 */
export function AudioButton({ audio, label, variant, slow = false }: AudioButtonProps) {
  const nowPlaying = useSyncExternalStore(audioPlayer.subscribe, audioPlayer.getNowPlaying);

  if (audio === null) return null;

  const reason = unavailableReason(audio);
  const rate = slow ? SLOW_RATE : NORMAL_RATE;
  const url = audio.clip_id === null ? undefined : audioUrl(audio.clip_id);
  const playing = url !== undefined && nowPlaying?.url === url && nowPlaying.rate === rate;
  const Icon = slow ? Turtle : Volume2;

  function handleClick(event: MouseEvent) {
    // Os botões ficam dentro de áreas clicáveis (cartão de revisão): o toque é só do áudio.
    event.stopPropagation();
    if (reason !== undefined) {
      toast.info(reason, { id: reason });
      return;
    }
    if (url === undefined) return;
    void audioPlayer.play(url, {
      rate,
      onError: () => {
        toast.error(AUDIO_PLAY_ERROR_MESSAGE);
      },
    });
  }

  return (
    <Button
      type="button"
      variant={variant === "term" ? "outline" : "ghost"}
      size={variant === "term" ? "icon" : "icon-xs"}
      aria-label={`${slow ? "Ouvir devagar" : "Ouvir"}: ${label}`}
      title={reason}
      aria-disabled={reason !== undefined || undefined}
      data-playing={playing || undefined}
      className="data-playing:text-primary aria-disabled:cursor-not-allowed aria-disabled:opacity-50"
      // Sem foco no clique: o espaço segue com o atalho da revisão (revelar), não com este botão.
      onMouseDown={(event) => {
        event.preventDefault();
      }}
      onClick={handleClick}
    >
      <Icon aria-hidden="true" />
    </Button>
  );
}
