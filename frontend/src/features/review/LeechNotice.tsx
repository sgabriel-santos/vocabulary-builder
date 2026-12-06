import { Link } from "@tanstack/react-router";

import { Button } from "@/components/ui/button";

import { leechMessage } from "./labels";

interface LeechNoticeProps {
  termId: string;
  lapses: number;
  disabled: boolean;
  onSuspend: () => void;
}

/** RF-015: só sugere; nunca suspende sozinho. */
export function LeechNotice({ termId, lapses, disabled, onSuspend }: LeechNoticeProps) {
  return (
    <div
      role="note"
      className="space-y-3 rounded-md border border-amber-500/50 bg-amber-500/10 p-3 text-sm"
    >
      <p>{leechMessage(lapses)}</p>
      <div className="flex flex-wrap gap-2">
        <Link
          to="/terms/$termId"
          params={{ termId }}
          className="text-primary self-center underline-offset-4 hover:underline"
        >
          Abrir o termo
        </Link>
        <Button variant="outline" size="sm" disabled={disabled} onClick={onSuspend}>
          Suspender
        </Button>
      </div>
    </div>
  );
}
