import { RepeatIcon } from "lucide-react";

import { Button } from "@/components/ui/button";

import { SWITCH_TO_RECOGNITION } from "../labels";

export function SwitchButton({ disabled, onSwitch }: { disabled: boolean; onSwitch: () => void }) {
  return (
    <Button
      type="button"
      variant="ghost"
      className="text-primary hover:text-primary w-full"
      disabled={disabled}
      onClick={onSwitch}
    >
      <RepeatIcon aria-hidden="true" />
      {SWITCH_TO_RECOGNITION}
    </Button>
  );
}
