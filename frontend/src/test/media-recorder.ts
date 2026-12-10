import { vi } from "vitest";

/** `MediaRecorder` simulado: `stop()` entrega um trecho com o tipo e dispara `onstop` na hora. */
export class FakeMediaRecorder {
  static supportedTypes = new Set<string>(["audio/webm;codecs=opus", "audio/webm"]);
  static instances: FakeMediaRecorder[] = [];

  static isTypeSupported(type: string): boolean {
    return FakeMediaRecorder.supportedTypes.has(type);
  }

  state: RecordingState = "inactive";
  readonly stream: MediaStream;
  readonly options: MediaRecorderOptions;
  readonly mimeType: string;
  ondataavailable: ((event: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;
  onerror: ((event: Event) => void) | null = null;

  constructor(stream: MediaStream, options: MediaRecorderOptions = {}) {
    this.stream = stream;
    this.options = options;
    this.mimeType = options.mimeType ?? "audio/webm";
    FakeMediaRecorder.instances.push(this);
  }

  start() {
    this.state = "recording";
  }

  stop() {
    if (this.state === "inactive") return;
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob([new Uint8Array([0x1a, 0x45, 0xdf, 0xa3])]) });
    this.onstop?.();
  }

  /** Erro do dispositivo no meio da gravação. */
  fail() {
    this.onerror?.(new Event("error"));
  }
}

export interface FakeMicrophone {
  getUserMedia: ReturnType<typeof vi.fn>;
  tracks: { stop: ReturnType<typeof vi.fn> }[];
  stream: MediaStream;
}

export function fakeMicrophone(): FakeMicrophone {
  const tracks = [{ stop: vi.fn() }];
  const stream = { getTracks: () => tracks } as unknown as MediaStream;
  const getUserMedia = vi.fn(() => Promise.resolve(stream));
  return { getUserMedia, tracks, stream };
}

/** Instala o gravador e o microfone simulados; `uninstallRecording` desfaz. */
export function installRecording(microphone: FakeMicrophone = fakeMicrophone()): FakeMicrophone {
  FakeMediaRecorder.instances = [];
  FakeMediaRecorder.supportedTypes = new Set(["audio/webm;codecs=opus", "audio/webm"]);
  vi.stubGlobal("MediaRecorder", FakeMediaRecorder);
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: { getUserMedia: microphone.getUserMedia },
  });
  return microphone;
}

export function uninstallRecording() {
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "mediaDevices");
}

export function lastRecorder(): FakeMediaRecorder {
  const recorder = FakeMediaRecorder.instances.at(-1);
  if (recorder === undefined) throw new Error("nenhum gravador criado");
  return recorder;
}
