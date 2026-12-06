import { Link } from "@tanstack/react-router";

import { buttonVariants } from "@/components/ui/button";

/** "Continuar revisando" ignora o limite de revisões do dia (RF-011). */
export function ContinueButton({ remaining }: { remaining: number }) {
  return (
    <Link to="/review" search={{ extend: true }} className={buttonVariants({ size: "lg" })}>
      Continuar revisando ({remaining} restantes)
    </Link>
  );
}
