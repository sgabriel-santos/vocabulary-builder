/// <reference types="node" />
import { readFileSync } from "node:fs";

// O Vitest entrega vazio o import de CSS; lê o arquivo direto.
const css = readFileSync("src/index.css", "utf8");

const root = /:root\s*\{([^}]*)\}/.exec(css)?.[1] ?? "";

function token(name: string): string {
  const value = new RegExp(`--${name}:\\s*(#[0-9a-f]{6});`, "i").exec(root)?.[1];
  if (!value) throw new Error(`Token sem valor hexadecimal: --${name}`);
  return value;
}

function luminance(hex: string): number {
  const [r = 0, g = 0, b = 0] = [1, 3, 5].map((start) => {
    const channel = parseInt(hex.slice(start, start + 2), 16) / 255;
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(first: string, second: string): number {
  const [dark = 0, light = 0] = [luminance(first), luminance(second)].sort((a, b) => a - b);
  return (light + 0.05) / (dark + 0.05);
}

const SURFACES = ["background", "card"];

const PAIRS: [text: string, backgrounds: string[]][] = [
  ["foreground", [...SURFACES, "muted", "coral", "highlight"]],
  ["card-foreground", ["card"]],
  ["popover-foreground", ["popover"]],
  ["primary-foreground", ["primary", "primary-strong"]],
  ["primary", SURFACES],
  ["secondary-foreground", ["secondary"]],
  ["accent-foreground", ["accent"]],
  ["muted-foreground", [...SURFACES, "muted"]],
  ["destructive", SURFACES],
  ["streak-text", SURFACES],
  ["streak-on-soft", ["streak-soft"]],
  ["success-text", [...SURFACES, "success-soft"]],
  ["warning-text", [...SURFACES, "warning-soft"]],
  ["danger-text", [...SURFACES, "danger-soft"]],
];

describe("tokens de cor", () => {
  it.each(PAIRS.flatMap(([text, backgrounds]) => backgrounds.map((bg) => [text, bg] as const)))(
    "%s sobre %s tem contraste de pelo menos 4,5:1",
    (text, background) => {
      expect(contrast(token(text), token(background))).toBeGreaterThanOrEqual(4.5);
    },
  );
});
