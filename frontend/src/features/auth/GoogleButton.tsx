import { Button } from "@/components/ui/button";

import { GoogleG } from "./GoogleG";

export function GoogleButton({ waiting, onClick }: { waiting: boolean; onClick: () => void }) {
  return (
    <Button
      type="button"
      variant="outline"
      className="border-border-strong h-13 w-full gap-2.5 text-base font-semibold"
      disabled={waiting}
      onClick={onClick}
    >
      <GoogleG />
      Continuar com o Google
    </Button>
  );
}
