import { Link } from "@tanstack/react-router";
import type { MouseEvent } from "react";

import { buttonVariants } from "@/components/ui/button";

/** "Continuar revisando" ignora o limite de revisões do dia (RF-011 da E3). */
export function ContinueButton({
  remaining,
  variant = "default",
  onClick,
}: {
  remaining: number;
  variant?: "default" | "outline";
  onClick?: (event: MouseEvent) => void;
}) {
  return (
    <Link
      to="/review"
      search={{ extend: true }}
      onClick={onClick}
      className={buttonVariants({ variant, size: "lg" })}
    >
      Continuar revisando · {remaining}
    </Link>
  );
}
