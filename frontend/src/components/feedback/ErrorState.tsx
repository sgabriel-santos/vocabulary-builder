import { RefreshCw, WifiOff, X } from "lucide-react";

import { Button } from "@/components/ui/button";

import { BalloonArt } from "./BalloonArt";
import { StatePanel } from "./StatePanel";

interface ErrorStateProps {
  /** Completa "Não foi possível carregar …", ex.: "os termos". */
  what: string;
  onRetry: () => void;
  /** Ver `StatePanel`. */
  inline?: boolean;
}

export function ErrorState({ what, onRetry, inline }: ErrorStateProps) {
  return (
    <StatePanel
      role="alert"
      inline={inline}
      art={<BalloonArt icon={WifiOff} badge={X} tone="muted" />}
      title={`Não foi possível carregar ${what}`}
      description="Verifique sua conexão e tente de novo."
      actions={
        <Button size="lg" onClick={onRetry}>
          <RefreshCw aria-hidden="true" />
          Tentar de novo
        </Button>
      }
    />
  );
}
