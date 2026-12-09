import { Mic, Square, Volume2 } from "lucide-react";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { toast } from "sonner";

import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { AUDIO_PLAY_ERROR_MESSAGE } from "@/features/audio/AudioButton";
import { audioPlayer } from "@/features/audio/audio-player";

import {
  isPermissionDenied,
  RECORDING_MAX_MS,
  recordingSupport,
  startRecording,
  type RecordingControl,
} from "./recorder";
import { recordingUrl } from "./recording-url";
import { useUploadRecording } from "./useUploadRecording";

type Recording = components["schemas"]["RecordingOut"];

export const RECORDING_UNSUPPORTED_MESSAGE = "Gravação não disponível neste navegador";
export const MICROPHONE_DENIED_MESSAGE = "Permita o uso do microfone para gravar";
export const MICROPHONE_FAILED_MESSAGE = "Não foi possível usar o microfone. Tente de novo.";
export const RECORDING_SAVE_FAILED_MESSAGE = "Não foi possível salvar a gravação. Tente de novo.";

type Phase =
  | { name: "idle" }
  | { name: "starting" }
  | { name: "recording"; elapsedMs: number }
  | { name: "uploading" };

function formatClock(ms: number): string {
  const seconds = Math.floor(ms / 1000);
  return `${String(Math.floor(seconds / 60))}:${String(seconds % 60).padStart(2, "0")}`;
}

interface RecorderProps {
  attemptId: string;
  /** Gravação já salva da tentativa; depois, o componente guarda a mais recente. */
  recording: Recording | null;
}

/** Gravar, ouvir e regravar a leitura da tentativa exibida (RF-012, RF-013, RN-012). */
export function Recorder({ attemptId, recording: initialRecording }: RecorderProps) {
  const [recording, setRecording] = useState(initialRecording);
  const [phase, setPhase] = useState<Phase>({ name: "idle" });
  const [error, setError] = useState<string | undefined>();
  const control = useRef<RecordingControl | null>(null);
  const mounted = useRef(true);
  const upload = useUploadRecording();
  const nowPlaying = useSyncExternalStore(audioPlayer.subscribe, audioPlayer.getNowPlaying);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      control.current?.cancel();
      control.current = null;
    };
  }, []);

  const supported = recordingSupport() === "supported";
  const url = recording === null ? undefined : recordingUrl(recording.recording_id);
  const playing = url !== undefined && nowPlaying?.url === url;

  function handleRecorded(blob: Blob) {
    control.current = null;
    if (!mounted.current) return;
    setPhase({ name: "uploading" });
    upload.mutate(
      { attemptId, blob },
      {
        onSuccess: (saved) => {
          setRecording(saved);
          setPhase({ name: "idle" });
        },
        onError: () => {
          setError(RECORDING_SAVE_FAILED_MESSAGE);
          setPhase({ name: "idle" });
        },
      },
    );
  }

  async function handleStart() {
    setError(undefined);
    // Um áudio por vez, e o microfone não capta a versão sugerida tocando (RF-013).
    audioPlayer.stop();
    setPhase({ name: "starting" });
    try {
      const started = await startRecording({
        maxMs: RECORDING_MAX_MS,
        onTick: (elapsedMs) => {
          if (mounted.current) setPhase({ name: "recording", elapsedMs });
        },
        onStop: handleRecorded,
        onError: () => {
          control.current = null;
          if (!mounted.current) return;
          setError(MICROPHONE_FAILED_MESSAGE);
          setPhase({ name: "idle" });
        },
      });
      if (!mounted.current) {
        started.cancel();
        return;
      }
      control.current = started;
      setPhase({ name: "recording", elapsedMs: 0 });
    } catch (startError) {
      if (!mounted.current) return;
      setError(
        isPermissionDenied(startError) ? MICROPHONE_DENIED_MESSAGE : MICROPHONE_FAILED_MESSAGE,
      );
      setPhase({ name: "idle" });
    }
  }

  function handlePlay() {
    if (url === undefined) return;
    void audioPlayer.play(url, {
      onError: () => {
        toast.error(AUDIO_PLAY_ERROR_MESSAGE);
      },
    });
  }

  let controls;
  if (!supported) {
    controls = (
      <>
        <Button type="button" variant="outline" size="sm" disabled>
          <Mic aria-hidden="true" />
          Gravar
        </Button>
        <span className="text-muted-foreground text-sm">{RECORDING_UNSUPPORTED_MESSAGE}</span>
      </>
    );
  } else if (phase.name === "recording") {
    controls = (
      <>
        <Button
          type="button"
          variant="destructive"
          size="sm"
          onClick={() => control.current?.stop()}
        >
          <Square aria-hidden="true" />
          Parar
        </Button>
        <span role="timer" aria-live="off" className="text-sm tabular-nums">
          Gravando… {formatClock(phase.elapsedMs)} / {formatClock(RECORDING_MAX_MS)}
        </span>
      </>
    );
  } else if (phase.name === "uploading") {
    controls = <span className="text-muted-foreground text-sm">Salvando gravação…</span>;
  } else {
    controls = (
      <>
        {recording !== null && (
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
        )}
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={phase.name === "starting"}
          onClick={() => void handleStart()}
        >
          <Mic aria-hidden="true" />
          {recording === null ? "Gravar" : "Regravar"}
        </Button>
      </>
    );
  }

  return (
    <div aria-label="Sua gravação" role="group" className="space-y-1">
      <div className="flex flex-wrap items-center gap-2">{controls}</div>
      {error !== undefined && (
        <p role="alert" className="text-destructive text-sm">
          {error}
        </p>
      )}
    </div>
  );
}
