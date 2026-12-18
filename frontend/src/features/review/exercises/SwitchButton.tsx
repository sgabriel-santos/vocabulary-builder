import { Button } from "@/components/ui/button";

import { SWITCH_TO_RECOGNITION } from "../labels";

export function SwitchButton({ disabled, onSwitch }: { disabled: boolean; onSwitch: () => void }) {
  return (
    <Button variant="ghost" size="sm" disabled={disabled} onClick={onSwitch}>
      {SWITCH_TO_RECOGNITION}
    </Button>
  );
}
