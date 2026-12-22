import { RotateCw, WifiOff, X } from "lucide-react";

import { Button } from "@/components/ui/button";

import { BalloonArt } from "./BalloonArt";

interface ErrorStateProps {
  /** Completa "Não foi possível carregar …", ex.: "os termos". */
  what: string;
  onRetry: () => void;
}

export function ErrorState({ what, onRetry }: ErrorStateProps) {
  return (
    <div role="alert" className="flex flex-col items-center gap-3 px-2 py-10 text-center">
      <BalloonArt icon={WifiOff} badge={X} muted />
      <h2 className="font-heading text-[1.375rem] leading-tight font-bold">
        Não foi possível carregar {what}.
      </h2>
      <p className="text-muted-foreground max-w-105 leading-relaxed text-pretty">
        Verifique sua conexão e tente de novo.
      </p>
      <Button size="lg" className="mt-3 w-full sm:w-auto" onClick={onRetry}>
        <RotateCw aria-hidden="true" />
        Tentar de novo
      </Button>
    </div>
  );
}
