import { ArrowLeftRightIcon } from "lucide-react";

import { Button } from "@/components/ui/button";

import { SWITCH_TO_RECOGNITION } from "../labels";

export function SwitchButton({ disabled, onSwitch }: { disabled: boolean; onSwitch: () => void }) {
  return (
    <Button
      type="button"
      variant="ghost"
      className="text-primary hover:text-primary mx-auto flex gap-2 px-3 font-semibold lg:text-[0.9375rem]"
      disabled={disabled}
      onClick={onSwitch}
    >
      <ArrowLeftRightIcon aria-hidden="true" className="size-4.5" />
      {SWITCH_TO_RECOGNITION}
    </Button>
  );
}
