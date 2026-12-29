import { Link } from "@tanstack/react-router";

import { buttonVariants } from "@/components/ui/button";

/** Botão dos avisos do limite da pessoa. */
export function UsageLink() {
  return (
    <Link
      to="/settings"
      hash="ai"
      className={buttonVariants({
        variant: "ghost",
        className: "bg-card rounded-[0.75rem] px-3.5",
      })}
    >
      Ver uso
    </Link>
  );
}
