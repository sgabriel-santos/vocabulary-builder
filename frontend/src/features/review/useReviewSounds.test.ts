import { renderHook } from "@testing-library/react";

import { soundEffects } from "@/features/audio/sound-effects";

import { useReviewSounds } from "./useReviewSounds";

const play = vi.spyOn(soundEffects, "play").mockImplementation(() => undefined);

const setup = (enabled = true) =>
  renderHook((on: boolean) => useReviewSounds(on), { initialProps: enabled }).result;
const played = () => play.mock.calls.map(([effect]) => effect);

beforeEach(() => {
  play.mockClear();
});

describe("useReviewSounds", () => {
  it("o tom sobe até o terceiro acerto seguido e fica nele", () => {
    const sounds = setup();
    for (let i = 0; i < 4; i += 1) sounds.current.answered("correct");
    expect(played()).toEqual(["correct1", "correct2", "correct3", "correct3"]);
  });

  it.each(["wrong", "close"] as const)("%s recomeça a sequência", (outcome) => {
    const sounds = setup();
    sounds.current.answered("correct");
    sounds.current.answered(outcome);
    sounds.current.answered("correct");
    expect(played()).toEqual(["correct1", outcome, "correct1"]);
  });

  it("a nota toca só no cartão sem correção automática que não é o último", () => {
    const sounds = setup();
    sounds.current.graded({ corrected: true, last: false });
    sounds.current.graded({ corrected: false, last: true });
    expect(played()).toEqual([]);
    sounds.current.graded({ corrected: false, last: false });
    expect(played()).toEqual(["graded"]);
  });

  it("fim: comemoração com a meta batida, som curto nos extras", () => {
    const sounds = setup();
    sounds.current.ended(true);
    sounds.current.ended(false);
    expect(played()).toEqual(["goal", "finish"]);
  });

  it("desligado não toca nada", () => {
    const sounds = setup(false);
    sounds.current.answered("correct");
    sounds.current.graded({ corrected: false, last: false });
    sounds.current.ended(true);
    expect(played()).toEqual([]);
  });
});
