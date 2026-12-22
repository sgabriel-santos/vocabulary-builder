import { Link } from "@tanstack/react-router";

import { buttonVariants } from "@/components/ui/button";

/** "Continuar revisando" ignora o limite de revisões do dia (RF-011 da E3). */
export function ContinueButton({
  remaining,
  variant = "default",
}: {
  remaining: number;
  variant?: "default" | "outline";
}) {
  return (
    <Link
      to="/review"
      search={{ extend: true }}
      className={buttonVariants({ variant, size: "lg" })}
    >
      Continuar revisando · {remaining}
    </Link>
  );
}
