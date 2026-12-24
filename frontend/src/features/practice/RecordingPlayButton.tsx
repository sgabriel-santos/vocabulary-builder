import { PlayIcon } from "lucide-react";
import { useSyncExternalStore } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { AUDIO_PLAY_ERROR_MESSAGE } from "@/features/audio/AudioButton";
import { audioPlayer } from "@/features/audio/audio-player";
import { PlayingIcon } from "@/features/audio/PlayingIcon";
import { cn } from "@/lib/utils";

import { recordingUrl } from "./recording-url";

/** Ouve a gravação pelo `audioPlayer` (um áudio por vez), com a URL servida pela API. */
export function RecordingPlayButton({
  recordingId,
  label = "Ouvir gravação",
  className,
}: {
  recordingId: string;
  label?: string;
  className?: string;
}) {
  const nowPlaying = useSyncExternalStore(audioPlayer.subscribe, audioPlayer.getNowPlaying);
  const url = recordingUrl(recordingId);
  const playing = nowPlaying?.url === url;

  function handlePlay() {
    void audioPlayer.play(url, {
      onError: () => {
        toast.error(AUDIO_PLAY_ERROR_MESSAGE);
      },
    });
  }

  return (
    <Button
      type="button"
      variant="outline"
      data-playing={playing || undefined}
      className={cn("data-playing:text-primary h-10 rounded-xl px-3 font-semibold", className)}
      onClick={handlePlay}
    >
      {playing ? <PlayingIcon /> : <PlayIcon aria-hidden="true" className="fill-current" />}
      {label}
    </Button>
  );
}
