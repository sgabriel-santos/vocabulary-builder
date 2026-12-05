import { useState } from "react";

import { cn } from "@/lib/utils";

interface RevealProps {
  children: string;
  label?: string;
  className?: string;
}

/** Tradução de apoio oculta até o toque (RF-006): primeiro o usuário tenta entender em inglês. */
export function Reveal({ children, label = "Mostrar tradução", className }: RevealProps) {
  const [shown, setShown] = useState(false);

  if (shown) {
    return <span className={cn("text-muted-foreground", className)}>{children}</span>;
  }
  return (
    <button
      type="button"
      className={cn(
        "text-primary text-sm underline decoration-dotted underline-offset-4 hover:decoration-solid",
        className,
      )}
      onClick={() => {
        setShown(true);
      }}
    >
      {label}
    </button>
  );
}
