import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse } from "msw";

import type { components } from "@/api/schema";
import { audioPlayer } from "@/features/audio/audio-player";
import { http } from "@/test/handlers";
import {
  fakeMicrophone,
  FakeMediaRecorder,
  installRecording,
  lastRecorder,
  uninstallRecording,
} from "@/test/media-recorder";
import { renderWithQuery } from "@/test/render";
import { server } from "@/test/server";

import {
  MICROPHONE_DENIED_MESSAGE,
  MICROPHONE_FAILED_MESSAGE,
  Recorder,
  RECORDING_SAVE_FAILED_MESSAGE,
  RECORDING_UNSUPPORTED_MESSAGE,
} from "./Recorder";
import { RECORDING_MAX_MS } from "./recorder";
import { ATTEMPT_ID } from "./test-data";

type Recording = components["schemas"]["RecordingOut"];

const FIRST_ID = "66666666-6666-4666-8666-666666666661";
const SECOND_ID = "66666666-6666-4666-8666-666666666662";

function recording(id: string, mimeType = "audio/webm"): Recording {
  return { recording_id: id, mime_type: mimeType, recorded_at: "2026-12-09T12:00:00Z" };
}

interface Upload {
  attemptId: string;
  contentType: string | null;
  size: number;
}

/** Cada upload devolve o próximo resultado da lista (o último se repete). */
function serveUploads(...results: (Recording | Response)[]) {
  const uploads: Upload[] = [];
  server.use(
    http.put(
      "/api/v1/practice/attempts/{attempt_id}/recording",
      async ({ request, params, response }) => {
        const data = await request.arrayBuffer();
        uploads.push({
          attemptId: params.attempt_id,
          contentType: request.headers.get("content-type"),
          size: data.byteLength,
        });
        const result = results[Math.min(uploads.length - 1, results.length - 1)];
        if (result === undefined || result instanceof Response)
          return response.untyped(result ?? HttpResponse.error());
        return response(200).json(result);
      },
    ),
  );
  return uploads;
}

function renderRecorder(initial: Recording | null = null, user = userEvent.setup()) {
  const view = renderWithQuery(<Recorder attemptId={ATTEMPT_ID} recording={initial} />);
  return { ...view, user };
}

afterEach(() => {
  uninstallRecording();
  vi.restoreAllMocks();
  vi.useRealTimers();
  audioPlayer.stop();
});

describe("Recorder", () => {
  it("sem suporte: botão desativado com o motivo", () => {
    renderRecorder();

    expect(screen.getByRole("button", { name: "Gravar e comparar" })).toBeDisabled();
    expect(screen.getByText(RECORDING_UNSUPPORTED_MESSAGE)).toBeInTheDocument();
  });

  it("permissão negada: mostra a mensagem e o botão continua disponível", async () => {
    const microphone = fakeMicrophone();
    microphone.getUserMedia.mockRejectedValueOnce(new DOMException("no", "NotAllowedError"));
    installRecording(microphone);
    const { user } = renderRecorder();

    await user.click(screen.getByRole("button", { name: "Gravar e comparar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(MICROPHONE_DENIED_MESSAGE);
    expect(screen.getByRole("button", { name: "Gravar e comparar" })).toBeEnabled();
    expect(FakeMediaRecorder.instances).toHaveLength(0);
  });

  it("outro erro do microfone: mensagem própria", async () => {
    const microphone = fakeMicrophone();
    microphone.getUserMedia.mockRejectedValueOnce(new DOMException("no", "NotFoundError"));
    installRecording(microphone);
    const { user } = renderRecorder();

    await user.click(screen.getByRole("button", { name: "Gravar e comparar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(MICROPHONE_FAILED_MESSAGE);
  });

  it("gravar para o áudio atual; Parar envia o blob e libera ouvir e regravar", async () => {
    const microphone = installRecording();
    const uploads = serveUploads(recording(FIRST_ID));
    const stopSpy = vi.spyOn(audioPlayer, "stop");
    const playSpy = vi.spyOn(audioPlayer, "play").mockResolvedValue(undefined);
    const { user } = renderRecorder();

    await user.click(screen.getByRole("button", { name: "Gravar e comparar" }));

    expect(stopSpy).toHaveBeenCalled();
    expect(await screen.findByRole("timer")).toHaveTextContent("Gravando… 0:00 / 0:30");

    await user.click(screen.getByRole("button", { name: "Parar" }));

    expect(await screen.findByRole("button", { name: "Regravar" })).toBeInTheDocument();
    expect(uploads).toEqual([
      { attemptId: ATTEMPT_ID, contentType: "audio/webm;codecs=opus", size: 4 },
    ]);
    expect(microphone.tracks[0]?.stop).toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Ouvir gravação" }));

    expect(playSpy).toHaveBeenCalledWith(
      `/api/v1/practice/recordings/${FIRST_ID}`,
      expect.anything(),
    );
  });

  it("para sozinho em 30 s, com cronômetro, e envia com o tipo gravado", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    installRecording();
    FakeMediaRecorder.supportedTypes = new Set(["audio/mp4"]);
    const uploads = serveUploads(recording(FIRST_ID, "audio/mp4"));
    const { user } = renderRecorder(
      null,
      userEvent.setup({ advanceTimers: (ms) => vi.advanceTimersByTime(ms) }),
    );

    await user.click(screen.getByRole("button", { name: "Gravar e comparar" }));
    await screen.findByRole("timer");
    await act(() => vi.advanceTimersByTimeAsync(12_000));

    expect(screen.getByRole("timer")).toHaveTextContent("Gravando… 0:12 / 0:30");

    await act(() => vi.advanceTimersByTimeAsync(RECORDING_MAX_MS - 12_000));

    expect(await screen.findByRole("button", { name: "Regravar" })).toBeInTheDocument();
    expect(uploads).toHaveLength(1);
    expect(uploads[0]?.contentType).toBe("audio/mp4");
    expect(screen.queryByRole("timer")).not.toBeInTheDocument();
  });

  it("regravar substitui a gravação (novo id)", async () => {
    installRecording();
    const uploads = serveUploads(recording(SECOND_ID));
    const playSpy = vi.spyOn(audioPlayer, "play").mockResolvedValue(undefined);
    const { user } = renderRecorder(recording(FIRST_ID));

    await user.click(screen.getByRole("button", { name: "Regravar" }));
    await user.click(await screen.findByRole("button", { name: "Parar" }));
    await screen.findByRole("button", { name: "Regravar" });
    await user.click(screen.getByRole("button", { name: "Ouvir gravação" }));

    expect(uploads).toHaveLength(1);
    expect(playSpy).toHaveBeenCalledWith(
      `/api/v1/practice/recordings/${SECOND_ID}`,
      expect.anything(),
    );
  });

  it("falha ao salvar: mensagem e a gravação anterior continua", async () => {
    installRecording();
    serveUploads(HttpResponse.json({ detail: { code: "recording_unsupported" } }, { status: 415 }));
    const playSpy = vi.spyOn(audioPlayer, "play").mockResolvedValue(undefined);
    const { user } = renderRecorder(recording(FIRST_ID));

    await user.click(screen.getByRole("button", { name: "Regravar" }));
    await user.click(await screen.findByRole("button", { name: "Parar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(RECORDING_SAVE_FAILED_MESSAGE);
    await user.click(screen.getByRole("button", { name: "Ouvir gravação" }));
    expect(playSpy).toHaveBeenCalledWith(
      `/api/v1/practice/recordings/${FIRST_ID}`,
      expect.anything(),
    );
  });

  it("falha de rede ao salvar também mostra a mensagem", async () => {
    installRecording();
    serveUploads(HttpResponse.error());
    const { user } = renderRecorder();

    await user.click(screen.getByRole("button", { name: "Gravar e comparar" }));
    await user.click(await screen.findByRole("button", { name: "Parar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(RECORDING_SAVE_FAILED_MESSAGE);
    expect(screen.getByRole("button", { name: "Gravar e comparar" })).toBeEnabled();
  });

  it("erro do microfone no meio: volta ao estado anterior sem enviar", async () => {
    installRecording();
    const uploads = serveUploads(recording(SECOND_ID));
    const { user } = renderRecorder(recording(FIRST_ID));

    await user.click(screen.getByRole("button", { name: "Regravar" }));
    await screen.findByRole("timer");
    act(() => {
      lastRecorder().fail();
    });

    expect(await screen.findByRole("alert")).toHaveTextContent(MICROPHONE_FAILED_MESSAGE);
    expect(screen.getByRole("button", { name: "Ouvir gravação" })).toBeInTheDocument();
    expect(uploads).toHaveLength(0);
  });

  it("desmontar durante a gravação libera o microfone sem enviar", async () => {
    const microphone = installRecording();
    const uploads = serveUploads(recording(FIRST_ID));
    const { user, unmount } = renderRecorder();

    await user.click(screen.getByRole("button", { name: "Gravar e comparar" }));
    await screen.findByRole("timer");
    unmount();

    expect(microphone.tracks[0]?.stop).toHaveBeenCalled();
    expect(lastRecorder().state).toBe("inactive");
    expect(uploads).toHaveLength(0);
  });
});
