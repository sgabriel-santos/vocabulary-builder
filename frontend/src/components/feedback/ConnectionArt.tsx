import { createLucideIcon, Server, WifiOff, X } from "lucide-react";
import type { ComponentProps } from "react";

import { BalloonArt } from "./BalloonArt";

const ClockHands = createLucideIcon("clock-hands", [["path", { d: "M12 5v7l4 3", key: "hands" }]]);

/** Balões das falhas de conexão: sem internet ou sem resposta da API. */
export function ConnectionArt({
  offline,
  ...props
}: { offline: boolean } & Pick<ComponentProps<typeof BalloonArt>, "outline" | "className">) {
  return (
    <BalloonArt
      icon={offline ? WifiOff : Server}
      badge={offline ? X : ClockHands}
      tone="muted"
      {...props}
    />
  );
}
