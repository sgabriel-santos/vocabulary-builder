import { Volume2 } from "lucide-react";
import { useSyncExternalStore } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { AUDIO_PLAY_ERROR_MESSAGE } from "@/features/audio/AudioButton";
import { audioPlayer } from "@/features/audio/audio-player";

import { recordingUrl } from "./recording-url";

/** "Ouvir gravação" pelo `audioPlayer` (um áudio por vez), com a URL servida pela API. */
export function RecordingPlayButton({ recordingId }: { recordingId: string }) {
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
      variant="ghost"
      size="sm"
      data-playing={playing || undefined}
      className="data-playing:text-primary"
      onClick={handlePlay}
    >
      <Volume2 aria-hidden="true" />
      Ouvir gravação
    </Button>
  );
}
