import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { MockInstance } from "vitest";

import { renderWithRouter } from "@/test/render";

import { audioPlayer } from "./audio-player";
import { AudioButton } from "./AudioButton";
import { SentenceAudio } from "./SentenceAudio";

const READY = { status: "ready", clip_id: "clip-1" } as const;

describe("AudioButton", () => {
  let play: MockInstance<HTMLMediaElement["play"]>;

  beforeEach(() => {
    play = vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
    vi.spyOn(HTMLMediaElement.prototype, "pause").mockReturnValue(undefined);
  });
  afterEach(() => {
    audioPlayer.stop();
    vi.restoreAllMocks();
  });

  it("disponível toca a URL do áudio", async () => {
    const playSpy = vi.spyOn(audioPlayer, "play");
    await renderWithRouter(<AudioButton audio={READY} label="give up" variant="term" />);

    const button = screen.getByRole("button", { name: "Ouvir: give up" });
    expect(button).not.toHaveAttribute("aria-disabled");
    await userEvent.setup().click(button);

    expect(playSpy).toHaveBeenCalledWith(
      "/api/v1/audio/clip-1",
      expect.objectContaining({ rate: 1 }),
    );
    expect(play).toHaveBeenCalledOnce();
    expect(button).toHaveAttribute("data-playing");
  });

  it("anima o ícone só enquanto toca", async () => {
    await renderWithRouter(<AudioButton audio={READY} label="give up" variant="term" />);
    expect(screen.queryByTestId("playing-icon")).not.toBeInTheDocument();

    await userEvent.setup().click(screen.getByRole("button", { name: "Ouvir: give up" }));
    expect(screen.getByTestId("playing-icon")).toBeInTheDocument();

    act(() => {
      audioPlayer.stop();
    });
    expect(screen.queryByTestId("playing-icon")).not.toBeInTheDocument();
  });

  it("devagar pulsa o texto só no botão tocado", async () => {
    await renderWithRouter(<SentenceAudio audio={READY} label="a frase" />);

    await userEvent.setup().click(screen.getByRole("button", { name: "Ouvir devagar: a frase" }));

    expect(screen.getByText("0,75×")).toHaveClass("motion-safe:animate-audio-pulse");
    expect(screen.queryByTestId("playing-icon")).not.toBeInTheDocument();
  });

  it.each([
    [{ status: "generating", clip_id: null }, "Áudio sendo gerado"],
    [{ status: "generating", clip_id: "clip-1" }, "Áudio sendo gerado"],
    [{ status: "failed", clip_id: "clip-1" }, "Não foi possível gerar o áudio"],
  ] as const)("%j fica desativado com o motivo", async (audio, reason) => {
    await renderWithRouter(<AudioButton audio={audio} label="give up" variant="term" />);

    const button = screen.getByRole("button", { name: "Ouvir: give up" });
    expect(button).toHaveAttribute("aria-disabled", "true");
    expect(button).toHaveAccessibleDescription(reason);
  });

  it.each([
    [{ status: "generating", clip_id: "clip-1" }, "Áudio sendo gerado"],
    [{ status: "failed", clip_id: "clip-1" }, "Não foi possível gerar o áudio"],
  ] as const)("tocar %j desativado mostra o motivo na tela e não toca", async (audio, reason) => {
    const playSpy = vi.spyOn(audioPlayer, "play");
    const outer = vi.fn();
    await renderWithRouter(
      <div onClick={outer}>
        <AudioButton audio={audio} label="give up" variant="term" />
      </div>,
    );

    await userEvent.setup().click(screen.getByRole("button", { name: "Ouvir: give up" }));

    expect(await screen.findByText(reason)).toBeVisible();
    expect(playSpy).not.toHaveBeenCalled();
    expect(outer).not.toHaveBeenCalled();
  });

  it("sem áudio (termo sem enriquecimento) não mostra o botão", async () => {
    await renderWithRouter(<AudioButton audio={null} label="give up" variant="term" />);

    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("o clique não chega a quem está em volta", async () => {
    const outer = vi.fn();
    await renderWithRouter(
      <div onClick={outer}>
        <AudioButton audio={READY} label="give up" variant="term" />
      </div>,
    );

    await userEvent.setup().click(screen.getByRole("button", { name: "Ouvir: give up" }));

    expect(outer).not.toHaveBeenCalled();
  });

  it("erro ao tocar mostra a mensagem e um novo toque tenta de novo", async () => {
    play.mockRejectedValueOnce(new DOMException("network", "NotSupportedError"));
    await renderWithRouter(<AudioButton audio={READY} label="give up" variant="term" />);
    const user = userEvent.setup();
    const button = screen.getByRole("button", { name: "Ouvir: give up" });

    await user.click(button);
    expect(await screen.findByText("Não foi possível tocar o áudio.")).toBeInTheDocument();
    expect(button).not.toHaveAttribute("data-playing");

    await user.click(button);
    expect(play).toHaveBeenCalledTimes(2);
  });

  it("frase tem o botão normal e o de tartaruga, a 0,75×", async () => {
    const playSpy = vi.spyOn(audioPlayer, "play");
    await renderWithRouter(<SentenceAudio audio={READY} label="I gave up." />);

    await userEvent
      .setup()
      .click(screen.getByRole("button", { name: "Ouvir devagar: I gave up." }));

    expect(screen.getByRole("button", { name: "Ouvir: I gave up." })).not.toHaveAttribute(
      "aria-disabled",
    );
    expect(playSpy).toHaveBeenCalledWith(
      "/api/v1/audio/clip-1",
      expect.objectContaining({ rate: 0.75 }),
    );
  });

  it("frase sem áudio não mostra botões", async () => {
    await renderWithRouter(<SentenceAudio audio={null} label="I gave up." />);

    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});
