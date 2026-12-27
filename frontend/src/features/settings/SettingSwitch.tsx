import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";

export function SettingSwitch({
  id,
  label,
  help,
  checked,
  onChange,
}: {
  id: string;
  label: string;
  help?: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  const labelId = `${id}-label`;
  const helpId = `${id}-help`;
  return (
    <label className={cn("flex min-h-11 items-center gap-3.5", help && "pt-1.5")}>
      <span className="flex flex-1 flex-col gap-0.5">
        <span id={labelId} className="text-[0.9375rem] font-semibold">
          {label}
        </span>
        {help && (
          <span id={helpId} className="text-muted-foreground text-[0.8125rem] leading-[1.4]">
            {help}
          </span>
        )}
      </span>
      <Switch
        aria-labelledby={labelId}
        aria-describedby={help ? helpId : undefined}
        checked={checked}
        onCheckedChange={onChange}
      />
    </label>
  );
}
