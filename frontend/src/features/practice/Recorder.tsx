import { Mic, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { audioPlayer } from "@/features/audio/audio-player";

import {
  isPermissionDenied,
  RECORDING_MAX_MS,
  recordingSupport,
  startRecording,
  type RecordingControl,
} from "./recorder";
import { RecordingPlayButton } from "./RecordingPlayButton";
import { useUploadRecording } from "./useUploadRecording";

type Recording = components["schemas"]["RecordingOut"];

const BUTTON_CLASS = "h-10 rounded-xl px-3 font-semibold";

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
  /** Gravação já salva da tentativa; a enviada por este componente tem precedência. */
  recording: Recording | null;
  /** Para a gravação continuar lá se o componente for montado de novo. */
  onSaved?: (recording: Recording, attemptId: string) => void;
}

/** Gravar, ouvir e regravar a leitura da tentativa exibida (RF-012, RF-013, RN-012). */
export function Recorder({ attemptId, recording: initialRecording, onSaved }: RecorderProps) {
  const [uploaded, setUploaded] = useState<Recording>();
  // A prop muda quando um envio feito antes de remontar termina.
  const recording = uploaded ?? initialRecording;
  const [phase, setPhase] = useState<Phase>({ name: "idle" });
  const [error, setError] = useState<string | undefined>();
  const control = useRef<RecordingControl | null>(null);
  const mounted = useRef(true);
  const upload = useUploadRecording({
    onSaved: (saved, savedAttemptId) => {
      setUploaded(saved);
      onSaved?.(saved, savedAttemptId);
      setPhase({ name: "idle" });
    },
    onError: () => {
      // Sem o componente na tela, o alerta em linha não apareceria.
      if (!mounted.current) toast.error(RECORDING_SAVE_FAILED_MESSAGE);
      setError(RECORDING_SAVE_FAILED_MESSAGE);
      setPhase({ name: "idle" });
    },
  });

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      control.current?.cancel();
      control.current = null;
    };
  }, []);

  const supported = recordingSupport() === "supported";

  function handleRecorded(blob: Blob) {
    control.current = null;
    if (!mounted.current) return;
    setPhase({ name: "uploading" });
    upload.mutate({ attemptId, blob });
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

  let controls;
  if (!supported) {
    controls = (
      <>
        <Button type="button" variant="outline" className={BUTTON_CLASS} disabled>
          <Mic aria-hidden="true" />
          Gravar e comparar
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
          className={BUTTON_CLASS}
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
        {recording !== null && <RecordingPlayButton recordingId={recording.recording_id} />}
        <Button
          type="button"
          variant="outline"
          className={BUTTON_CLASS}
          disabled={phase.name === "starting"}
          onClick={() => void handleStart()}
        >
          <Mic aria-hidden="true" />
          {recording === null ? "Gravar e comparar" : "Regravar"}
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
