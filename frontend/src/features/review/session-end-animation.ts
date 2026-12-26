/** Instante do acorde final em `goal.mp3`: o salto e o confete caem junto com ele. */
const CHORD_MS = 870;
const COUNT_MS = 560;
const COUNT_STEP_MS = 150;
const CONFETTI = 46;
const COLORS = ["--coral", "--primary", "--highlight", "--success", "--streak"];

function countUp(numbers: HTMLElement[]): () => void {
  const finals = numbers.map((node) => node.textContent);
  const show = (progressOf: (index: number) => number) => {
    numbers.forEach((node, index) => {
      const final = finals[index] ?? "";
      node.textContent = final.replace(/\d+/, (digits) =>
        String(Math.round(Number(digits) * progressOf(index))),
      );
    });
  };
  const start = performance.now();
  let frame = 0;
  function tick() {
    const elapsed = performance.now() - start;
    show((index) => {
      const linear = Math.min(1, Math.max(0, (elapsed - index * COUNT_STEP_MS) / COUNT_MS));
      return 1 - (1 - linear) ** 3;
    });
    if (elapsed < COUNT_MS + numbers.length * COUNT_STEP_MS) frame = requestAnimationFrame(tick);
  }
  tick();
  return () => {
    cancelAnimationFrame(frame);
    show(() => 1);
  };
}

function throwConfetti(origin: DOMRect): () => void {
  // Camada fixa e recortada: as peças não criam rolagem lateral nem cobrem os botões.
  const layer = document.createElement("div");
  layer.setAttribute("aria-hidden", "true");
  layer.style.cssText = "position:fixed;inset:0;overflow:hidden;pointer-events:none;z-index:20";
  for (let i = 0; i < CONFETTI; i += 1) {
    const angle = (i / CONFETTI) * 2 * Math.PI + Math.random() * 0.3;
    const size = 6 + Math.random() * 6;
    const distance = 95 + Math.random() * 90;
    const x = Math.cos(angle) * distance;
    const y = Math.sin(angle) * distance * 0.85;
    const turn = Math.random() * 540 - 270;
    const strip = i % 2 === 1;
    const piece = document.createElement("span");
    Object.assign(piece.style, {
      position: "absolute",
      left: `${String(origin.left + origin.width / 2 - size / 2)}px`,
      top: `${String(origin.top + origin.height / 2 - size / 2)}px`,
      width: `${String(size)}px`,
      height: `${String(strip ? size / 2 : size)}px`,
      borderRadius: strip ? "2px" : "50%",
      background: `var(${COLORS[i % COLORS.length] ?? "--coral"})`,
      opacity: "0",
    });
    layer.append(piece);
    const at = (dx: number, dy: number, degrees: number) =>
      `translate(${String(dx)}px, ${String(dy)}px) rotate(${String(degrees)}deg)`;
    piece.animate(
      [
        { transform: at(0, 0, 0), opacity: 1 },
        { transform: at(x, y - 30, turn / 2), opacity: 1, offset: 0.35, easing: "ease-in" },
        { transform: at(x * 1.25, y + 230, turn), opacity: 0 },
      ],
      {
        duration: 1500 + Math.random() * 500,
        delay: CHORD_MS,
        easing: "cubic-bezier(0.15, 0.7, 0.3, 1)",
      },
    );
  }
  document.body.append(layer);
  const timer = setTimeout(() => {
    layer.remove();
  }, CHORD_MS + 2100);
  return () => {
    clearTimeout(timer);
    layer.remove();
  };
}

/**
 * Fim da sessão: os números sobem do zero e, com a meta batida, vem a festa em sincronia com
 * `goal.mp3`. Com "reduzir movimento", a tela já aparece pronta. Devolve a limpeza.
 */
export function animateSessionEnd(root: HTMLElement, celebrate: boolean): () => void {
  if (!("animate" in root) || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    return () => undefined;
  }
  const part = (name: string) => [...root.querySelectorAll<HTMLElement>(`[data-end="${name}"]`)];
  const numbers = part("number");
  const cleanups = [countUp(numbers)];

  if (celebrate) {
    const animations: Animation[] = [];
    const move = (name: string, frames: Keyframe[], options: KeyframeAnimationOptions) => {
      for (const node of part(name)) animations.push(node.animate(frames, options));
    };
    const [badge] = part("badge");
    if (badge) cleanups.push(throwConfetti(badge.getBoundingClientRect()));
    move(
      "badge",
      [
        { transform: "scale(0.5)", opacity: 0 },
        { transform: "scale(1.08)", opacity: 1, offset: 0.65 },
        { transform: "none" },
      ],
      { duration: 380, easing: "ease-out" },
    );
    move(
      "flame",
      [
        { transform: "none" },
        { transform: "scale(1.12, 0.82)", offset: 0.2 },
        { transform: "translateY(-16px) scale(0.92, 1.3)", offset: 0.5 },
        { transform: "scale(1.06, 0.94)", offset: 0.8 },
        { transform: "none" },
      ],
      { duration: 620, delay: CHORD_MS - 110, easing: "ease-in-out" },
    );
    move(
      "flame",
      [
        { transform: "none" },
        { transform: "scale(0.97, 1.05) rotate(-1.5deg)" },
        { transform: "scale(1.02, 0.98) rotate(1deg)" },
        { transform: "none" },
      ],
      { duration: 1900, delay: CHORD_MS + 650, iterations: Infinity, easing: "ease-in-out" },
    );
    move(
      "ring",
      [
        { transform: "scale(1)", opacity: 0.7 },
        { transform: "scale(1.9)", opacity: 0 },
      ],
      { duration: 700, delay: CHORD_MS, easing: "ease-out" },
    );
    move(
      "trophy",
      [
        { transform: "none" },
        { transform: "scale(1.35) rotate(-8deg)", offset: 0.45 },
        { transform: "none" },
      ],
      { duration: 420, delay: CHORD_MS + 170, easing: "ease-out" },
    );
    numbers.forEach((node, index) => {
      animations.push(
        node.animate([{ transform: "none" }, { transform: "scale(1.18)" }, { transform: "none" }], {
          duration: 260,
          delay: CHORD_MS + index * 75,
        }),
      );
    });
    cleanups.push(() => {
      for (const animation of animations) animation.cancel();
    });
  }
  return () => {
    for (const cleanup of cleanups) cleanup();
  };
}
