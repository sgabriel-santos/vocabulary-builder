import { RotateCw, WifiOff, X } from "lucide-react";

import { Button } from "@/components/ui/button";

import { BalloonArt } from "./BalloonArt";
import { StatePanel } from "./StatePanel";

interface ErrorStateProps {
  /** Completa "Não foi possível carregar …", ex.: "os termos". */
  what: string;
  onRetry: () => void;
}

export function ErrorState({ what, onRetry }: ErrorStateProps) {
  return (
    <StatePanel
      role="alert"
      art={<BalloonArt icon={WifiOff} badge={X} tone="muted" />}
      title={`Não foi possível carregar ${what}.`}
      description="Verifique sua conexão e tente de novo."
      actions={
        <Button size="lg" onClick={onRetry}>
          <RotateCw aria-hidden="true" />
          Tentar de novo
        </Button>
      }
    />
  );
}
