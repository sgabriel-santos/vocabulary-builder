export const RECORDING_MAX_MS = 30_000;
export const RECORDING_BITS_PER_SECOND = 64_000;
const TICK_MS = 250;

// MP4 primeiro: o Safari do iOS grava AAC desde o 14.5 e só toca WebM/Opus a partir do 17.4.
export const RECORDING_MIME_TYPES = ["audio/mp4", "audio/webm;codecs=opus", "audio/webm"] as const;

export type RecordingSupport = "supported" | "unsupported";

export interface RecordingControl {
  /** Encerra e entrega a gravação em `onStop`. */
  stop: () => void;
  /** Encerra sem entregar nada (erro do microfone ou tela desmontada). */
  cancel: () => void;
}

export interface StartRecordingOptions {
  maxMs?: number;
  onTick?: (elapsedMs: number) => void;
  onStop: (blob: Blob) => void;
  /** O gravador falhou no meio; nada é entregue. */
  onError?: () => void;
}

export function recordingSupport(): RecordingSupport {
  const hasRecorder = typeof MediaRecorder !== "undefined";
  // Fora de contexto seguro (HTTP sem ser localhost) o navegador não expõe `mediaDevices`.
  const devices = navigator.mediaDevices as MediaDevices | undefined;
  const hasMicrophone = typeof devices?.getUserMedia === "function";
  return hasRecorder && hasMicrophone ? "supported" : "unsupported";
}

/** Primeiro formato suportado; `""` deixa o navegador escolher. */
export function pickMimeType(): string {
  if (typeof MediaRecorder.isTypeSupported !== "function") return "";
  return RECORDING_MIME_TYPES.find((type) => MediaRecorder.isTypeSupported(type)) ?? "";
}

export function isPermissionDenied(error: unknown): boolean {
  return (
    error instanceof DOMException &&
    (error.name === "NotAllowedError" || error.name === "SecurityError")
  );
}

function releaseStream(stream: MediaStream) {
  for (const track of stream.getTracks()) track.stop();
}

/** Grava do microfone até `stop()` ou `maxMs`; rejeita se o microfone não puder ser aberto. */
export async function startRecording({
  maxMs = RECORDING_MAX_MS,
  onTick,
  onStop,
  onError,
}: StartRecordingOptions): Promise<RecordingControl> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const mimeType = pickMimeType();
  let recorder: MediaRecorder;
  try {
    recorder = new MediaRecorder(stream, {
      ...(mimeType === "" ? {} : { mimeType }),
      audioBitsPerSecond: RECORDING_BITS_PER_SECOND,
    });
  } catch (error) {
    releaseStream(stream);
    throw error;
  }

  const chunks: Blob[] = [];
  const startedAt = Date.now();
  let finished = false;
  let deliver = false;

  const tick = setInterval(() => {
    onTick?.(Math.min(Date.now() - startedAt, maxMs));
  }, TICK_MS);
  const limit = setTimeout(() => {
    finish(true);
  }, maxMs);

  function finish(keep: boolean) {
    if (finished) return;
    finished = true;
    deliver = keep;
    clearInterval(tick);
    clearTimeout(limit);
    if (recorder.state === "inactive") {
      releaseStream(stream);
      return;
    }
    recorder.stop();
    // Ao cancelar, o microfone é liberado já; ao parar, só no `stop` (depois do último trecho).
    if (!keep) releaseStream(stream);
  }

  recorder.ondataavailable = (event) => {
    if (event.data.size > 0) chunks.push(event.data);
  };
  recorder.onstop = () => {
    releaseStream(stream);
    if (deliver) onStop(new Blob(chunks, { type: recorder.mimeType || mimeType }));
  };
  recorder.onerror = () => {
    if (finished) return;
    finish(false);
    onError?.();
  };

  try {
    recorder.start();
  } catch (error) {
    finished = true;
    clearInterval(tick);
    clearTimeout(limit);
    releaseStream(stream);
    throw error;
  }

  return {
    stop: () => {
      finish(true);
    },
    cancel: () => {
      finish(false);
    },
  };
}
