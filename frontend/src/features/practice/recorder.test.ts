import {
  fakeMicrophone,
  FakeMediaRecorder,
  installRecording,
  lastRecorder,
  uninstallRecording,
} from "@/test/media-recorder";

import {
  isPermissionDenied,
  pickMimeType,
  RECORDING_BITS_PER_SECOND,
  RECORDING_MAX_MS,
  recordingSupport,
  startRecording,
} from "./recorder";

afterEach(() => {
  uninstallRecording();
  vi.useRealTimers();
});

describe("recordingSupport", () => {
  it("sem MediaRecorder não há suporte", () => {
    expect(recordingSupport()).toBe("unsupported");
  });

  it("sem getUserMedia não há suporte", () => {
    vi.stubGlobal("MediaRecorder", FakeMediaRecorder);
    expect(recordingSupport()).toBe("unsupported");
  });

  it("com os dois há suporte", () => {
    installRecording();
    expect(recordingSupport()).toBe("supported");
  });
});

describe("pickMimeType", () => {
  beforeEach(() => {
    installRecording();
  });

  it("prefere audio/mp4", () => {
    FakeMediaRecorder.supportedTypes = new Set(["audio/mp4", "audio/webm;codecs=opus"]);
    expect(pickMimeType()).toBe("audio/mp4");
  });

  it("cai para webm com opus e depois webm", () => {
    expect(pickMimeType()).toBe("audio/webm;codecs=opus");
    FakeMediaRecorder.supportedTypes = new Set(["audio/webm"]);
    expect(pickMimeType()).toBe("audio/webm");
  });

  it("sem nenhum da lista, deixa o navegador escolher", () => {
    FakeMediaRecorder.supportedTypes = new Set();
    expect(pickMimeType()).toBe("");
  });
});

describe("isPermissionDenied", () => {
  it("reconhece só NotAllowedError e SecurityError", () => {
    expect(isPermissionDenied(new DOMException("no", "NotAllowedError"))).toBe(true);
    expect(isPermissionDenied(new DOMException("no", "SecurityError"))).toBe(true);
    expect(isPermissionDenied(new DOMException("no", "NotFoundError"))).toBe(false);
    expect(isPermissionDenied(new Error("no"))).toBe(false);
  });
});

describe("startRecording", () => {
  it("grava com o tipo e a taxa escolhidos e entrega o blob ao parar", async () => {
    const microphone = installRecording();
    const onStop = vi.fn();
    const control = await startRecording({ onStop });

    expect(microphone.getUserMedia).toHaveBeenCalledWith({ audio: true });
    const recorder = lastRecorder();
    expect(recorder.options).toEqual({
      mimeType: "audio/webm;codecs=opus",
      audioBitsPerSecond: RECORDING_BITS_PER_SECOND,
    });
    expect(recorder.state).toBe("recording");

    control.stop();

    expect(onStop).toHaveBeenCalledTimes(1);
    const blob = onStop.mock.calls[0]?.[0] as Blob;
    expect(blob.type).toBe("audio/webm;codecs=opus");
    expect(blob.size).toBeGreaterThan(0);
    expect(microphone.tracks[0]?.stop).toHaveBeenCalled();
  });

  it("sem tipo escolhido, não passa mimeType", async () => {
    installRecording();
    FakeMediaRecorder.supportedTypes = new Set();
    await startRecording({ onStop: vi.fn() });
    expect(lastRecorder().options).toEqual({ audioBitsPerSecond: RECORDING_BITS_PER_SECOND });
  });

  it("para sozinho no limite e avisa o tempo decorrido", async () => {
    vi.useFakeTimers();
    installRecording();
    const onStop = vi.fn();
    const onTick = vi.fn();
    await startRecording({ onStop, onTick });

    vi.advanceTimersByTime(1000);
    expect(onTick).toHaveBeenLastCalledWith(1000);
    expect(onStop).not.toHaveBeenCalled();

    vi.advanceTimersByTime(RECORDING_MAX_MS - 1000);
    expect(onStop).toHaveBeenCalledTimes(1);
    expect(lastRecorder().state).toBe("inactive");

    onTick.mockClear();
    vi.advanceTimersByTime(1000);
    expect(onTick).not.toHaveBeenCalled();
  });

  it("cancelar libera o microfone sem entregar", async () => {
    vi.useFakeTimers();
    const microphone = installRecording();
    const onStop = vi.fn();
    const control = await startRecording({ onStop });

    control.cancel();
    control.stop();
    vi.advanceTimersByTime(RECORDING_MAX_MS);

    expect(onStop).not.toHaveBeenCalled();
    expect(microphone.tracks[0]?.stop).toHaveBeenCalled();
  });

  it("erro do dispositivo avisa sem entregar", async () => {
    const microphone = installRecording();
    const onStop = vi.fn();
    const onError = vi.fn();
    await startRecording({ onStop, onError });

    lastRecorder().fail();

    expect(onError).toHaveBeenCalledTimes(1);
    expect(onStop).not.toHaveBeenCalled();
    expect(microphone.tracks[0]?.stop).toHaveBeenCalled();
  });

  it("permissão negada rejeita sem criar o gravador", async () => {
    const microphone = fakeMicrophone();
    microphone.getUserMedia.mockRejectedValueOnce(new DOMException("no", "NotAllowedError"));
    installRecording(microphone);

    await expect(startRecording({ onStop: vi.fn() })).rejects.toSatisfy(isPermissionDenied);
    expect(FakeMediaRecorder.instances).toHaveLength(0);
  });
});
