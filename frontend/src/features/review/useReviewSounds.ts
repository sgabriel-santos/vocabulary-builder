import { useEffect, useRef } from "react";

import { type SoundEffect, soundEffects } from "@/features/audio/sound-effects";
import { onFirstGesture } from "@/features/audio/useAutoplay";

export type AnswerOutcome = "correct" | "close" | "wrong";

const CORRECT_IN_A_ROW: SoundEffect[] = ["correct1", "correct2", "correct3"];

/**
 * Sons da revisão. Só a múltipla escolha e a lacuna têm acerto e erro. Nas demais o usuário se dá a
 * nota: o toque é o mesmo para as quatro, para não premiar a nota alta nem punir o Again.
 */
export function useReviewSounds(enabled: boolean) {
  const streak = useRef(0);

  useEffect(() => {
    if (!enabled) return;
    return onFirstGesture(() => {
      soundEffects.unlock();
    });
  }, [enabled]);

  function play(effect: SoundEffect | undefined) {
    if (enabled && effect) soundEffects.play(effect);
  }

  return {
    answered(outcome: AnswerOutcome) {
      if (outcome !== "correct") {
        streak.current = 0;
        play(outcome);
        return;
      }
      play(CORRECT_IN_A_ROW[Math.min(streak.current, CORRECT_IN_A_ROW.length - 1)]);
      streak.current += 1;
    },
    /** Um som por cartão: o corrigido já tocou na resposta, e o último dá lugar ao do fim. */
    graded({ corrected, last }: { corrected: boolean; last: boolean }) {
      if (!corrected && !last) play("graded");
    },
    ended(celebrated: boolean) {
      play(celebrated ? "goal" : "finish");
    },
  };
}

export type ReviewSounds = ReturnType<typeof useReviewSounds>;
