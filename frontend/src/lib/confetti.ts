const CONFETTI = 46;
const COLORS = ["--coral", "--primary", "--highlight", "--success", "--streak"];

/** Confete a partir do centro de `origin`, depois de `delay` ms. Devolve a limpeza. */
export function throwConfetti(origin: DOMRect, delay: number): () => void {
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
        delay,
        easing: "cubic-bezier(0.15, 0.7, 0.3, 1)",
      },
    );
  }
  document.body.append(layer);
  const timer = setTimeout(() => {
    layer.remove();
  }, delay + 2100);
  return () => {
    clearTimeout(timer);
    layer.remove();
  };
}
