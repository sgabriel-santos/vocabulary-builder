import {
  BellIcon,
  BellOffIcon,
  CheckIcon,
  MonitorIcon,
  TriangleAlertIcon,
  type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { DeviceStatus } from "@/features/reminders/device";
import { hasStreakNotice } from "@/features/reminders/format";
import { cn } from "@/lib/utils";

import { SettingSwitch } from "./SettingSwitch";

/** De 06:00 a 21:00, de 30 em 30 minutos (RN-003). */
const TIME_OPTIONS = Array.from({ length: 31 }, (_, index) => {
  const hour = String(6 + Math.floor(index / 2)).padStart(2, "0");
  const value = `${hour}:${index % 2 === 0 ? "00" : "30"}`;
  return { value, label: value };
});

const TONES = {
  success: "bg-success-soft text-success-text",
  neutral: "bg-muted",
  warning: "bg-warning-soft text-warning-text",
};

const STATUS: Record<
  DeviceStatus,
  { tone: keyof typeof TONES; icon: LucideIcon; title: string; text?: string }
> = {
  active: { tone: "success", icon: CheckIcon, title: "Este celular recebe os avisos" },
  inactive: {
    tone: "neutral",
    icon: BellIcon,
    title: "Este celular ainda não recebe",
    text: "Falta permitir as notificações.",
  },
  blocked: {
    tone: "warning",
    icon: TriangleAlertIcon,
    title: "Notificações bloqueadas",
    text: "Para liberar: Configurações do Android › Apps › Nexo › Notificações.",
  },
  unsupported: {
    tone: "neutral",
    icon: BellOffIcon,
    title: "Este navegador não recebe avisos",
    text: "Abra o Nexo pelo app instalado no celular.",
  },
  computer: {
    tone: "neutral",
    icon: MonitorIcon,
    title: "Os avisos chegam só no celular",
    text: "Entre no Nexo pelo celular para ativar.",
  },
};

function DeviceNotice({ status, action }: { status: DeviceStatus; action?: ReactNode }) {
  const { tone, icon: Icon, title, text } = STATUS[status];
  return (
    <div
      role="status"
      className={cn("flex flex-wrap items-start gap-2.5 rounded-lg px-3.5 py-3", TONES[tone])}
    >
      <Icon aria-hidden="true" className="size-5 shrink-0" />
      <div className="flex-[1_1_11rem] text-sm leading-[1.45]">
        <p className="font-bold">{title}</p>
        {text && <p>{text}</p>}
      </div>
      {action}
    </div>
  );
}

interface RemindersSectionProps {
  enabled: boolean;
  time: string;
  /** Só com os lembretes ligados e salvos. */
  deviceStatus: DeviceStatus | undefined;
  onEnabledChange: (enabled: boolean) => void;
  onTimeChange: (time: string) => void;
  onActivate: () => void;
}

export function RemindersSection({
  enabled,
  time,
  deviceStatus,
  onEnabledChange,
  onTimeChange,
  onActivate,
}: RemindersSectionProps) {
  return (
    <>
      <h2 className="font-heading text-lg font-bold">Lembretes</h2>
      <SettingSwitch
        id="reminders"
        label="Lembrar de estudar"
        help="Só nos dias em que você ainda não estudou."
        checked={enabled}
        onChange={onEnabledChange}
      />
      {enabled && (
        <div className="flex items-center gap-3.5">
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <span id="reminder-time-label" className="text-[0.9375rem] font-bold">
              Horário
            </span>
            {hasStreakNotice(time) && (
              <span
                id="reminder-time-help"
                className="text-muted-foreground text-[0.8125rem] leading-[1.4]"
              >
                Com a ofensiva em risco, mais um aviso às 21h30.
              </span>
            )}
          </div>
          <Select
            items={TIME_OPTIONS}
            value={time}
            onValueChange={(value) => {
              if (value) onTimeChange(value);
            }}
          >
            <SelectTrigger
              aria-labelledby="reminder-time-label"
              aria-describedby={hasStreakNotice(time) ? "reminder-time-help" : undefined}
              className="flex-none font-bold"
            >
              <SelectValue />
            </SelectTrigger>
            <SelectContent alignItemWithTrigger={false} align="end">
              {TIME_OPTIONS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      )}
      {deviceStatus && (
        <DeviceNotice
          status={deviceStatus}
          action={
            deviceStatus === "inactive" && (
              <Button type="button" variant="outline" onClick={onActivate}>
                Ativar neste celular
              </Button>
            )
          }
        />
      )}
    </>
  );
}
