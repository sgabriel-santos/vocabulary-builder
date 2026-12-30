import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useEffect, useRef } from "react";

import { buttonVariants } from "@/components/ui/button";
import { AuthTitle } from "@/features/auth/AuthTitle";
import { languageName, type Language } from "@/features/languages/languages";
import { languagesQueryOptions } from "@/features/languages/useLanguages";
import { throwConfetti } from "@/lib/confetti";
import { cn } from "@/lib/utils";

const WELCOME: Record<Language, string> = { en: "Welcome!", ko: "환영해요!" };

// Depois da entrada da tela (`signup-step`), um balão responde ao outro.
const FIRST_MS = 250;
const SECOND_MS = 650;
const CONFETTI_MS = 900;

const BALLOON_CLASS =
  "motion-safe:animate-balloon-pop font-heading rounded-3xl px-5.5 py-3.5 text-2xl leading-tight font-bold";

/** Tela final do cadastro: comemora e leva ao início. */
export function SignupDone() {
  const balloons = useRef<HTMLDivElement>(null);
  const languages = useQuery(languagesQueryOptions()).data;
  const active = languages?.active;

  useEffect(() => {
    const node = balloons.current;
    if (!node || !("animate" in node)) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    return throwConfetti(node.getBoundingClientRect(), CONFETTI_MS);
  }, []);

  return (
    <div className="flex flex-col gap-6 pt-7 lg:pt-0">
      <div ref={balloons} className="flex flex-col gap-2.5 py-4">
        <p
          className={cn(BALLOON_CLASS, "bg-secondary text-primary-strong self-start rounded-bl-sm")}
          style={{ animationDelay: `${String(FIRST_MS)}ms` }}
        >
          Boas-vindas!
        </p>
        {active && (
          <p
            lang={active}
            className={cn(BALLOON_CLASS, "bg-coral text-foreground self-end rounded-br-sm")}
            style={{ animationDelay: `${String(SECOND_MS)}ms` }}
          >
            {WELCOME[active]}
          </p>
        )}
      </div>
      <div className="flex flex-col gap-2 text-center">
        <AuthTitle>Sua conta está pronta</AuthTitle>
        {active && (
          <p className="text-muted-foreground text-base text-balance">
            Agora é só anotar o que você quer aprender em{" "}
            {languageName(active, languages).toLowerCase()}.
          </p>
        )}
      </div>
      <Link to="/" replace className={buttonVariants({ size: "lg", className: "w-full" })}>
        Começar
      </Link>
    </div>
  );
}
