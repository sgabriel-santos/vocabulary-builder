import { BellOffIcon, CheckIcon, SmartphoneIcon, type LucideIcon } from "lucide-react";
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
import { timeZoneLabel } from "@/features/time-zone/time-zone-label";
import { cn } from "@/lib/utils";

import { SettingSwitch } from "./SettingSwitch";

/** De 06:00 a 21:00, de 30 em 30 minutos (RN-003). */
const TIME_OPTIONS = Array.from({ length: 31 }, (_, index) => {
  const hour = String(6 + Math.floor(index / 2)).padStart(2, "0");
  const value = `${hour}:${index % 2 === 0 ? "00" : "30"}`;
  return { value, label: value };
});

/** Fundo do aviso e cor do ícone e do título. */
const TONES = {
  success: { box: "bg-success-soft", accent: "text-success-text" },
  neutral: { box: "bg-background", accent: "text-foreground" },
  muted: { box: "bg-background", accent: "text-muted-foreground" },
  warning: { box: "bg-warning-soft", accent: "text-warning-text" },
};

const STATUS: Record<
  DeviceStatus,
  { tone: keyof typeof TONES; icon: LucideIcon; title: string; text?: string }
> = {
  active: { tone: "success", icon: CheckIcon, title: "Este celular recebe os avisos" },
  inactive: {
    tone: "neutral",
    icon: SmartphoneIcon,
    title: "Este celular ainda não recebe",
    text: "Falta permitir as notificações.",
  },
  blocked: {
    tone: "warning",
    icon: BellOffIcon,
    title: "Notificações bloqueadas",
    text: "Para liberar: Configurações do Android › Apps › Nexo › Notificações.",
  },
  unsupported: {
    tone: "muted",
    icon: BellOffIcon,
    title: "Este navegador não recebe avisos",
    text: "Abra o Nexo pelo app instalado no celular.",
  },
  computer: {
    tone: "muted",
    icon: SmartphoneIcon,
    title: "Os avisos chegam só no celular",
    text: "Entre no Nexo pelo celular para ativar.",
  },
};

function DeviceNotice({ status, action }: { status: DeviceStatus; action?: ReactNode }) {
  const { tone, icon: Icon, title, text } = STATUS[status];
  const { box, accent } = TONES[tone];
  return (
    <div role="status" className={cn("flex flex-col gap-3 rounded-lg px-3.5 py-3", box)}>
      <div className="flex gap-3">
        <Icon aria-hidden="true" strokeWidth={2.2} className={cn("size-5.5 shrink-0", accent)} />
        <div className="text-muted-foreground flex-1 text-sm leading-[1.4]">
          <p className={cn("text-[0.9375rem] font-bold", accent)}>{title}</p>
          {text && <p>{text}</p>}
        </div>
      </div>
      {action}
    </div>
  );
}

interface RemindersSectionProps {
  enabled: boolean;
  time: string;
  /** Região do fuso da conta, mesmo no computador. */
  timeZone: string;
  /** Só com os lembretes ligados e salvos. */
  deviceStatus: DeviceStatus | undefined;
  onEnabledChange: (enabled: boolean) => void;
  onTimeChange: (time: string) => void;
  onActivate: () => void;
}

export function RemindersSection({
  enabled,
  time,
  timeZone,
  deviceStatus,
  onEnabledChange,
  onTimeChange,
  onActivate,
}: RemindersSectionProps) {
  const zoneLabel = timeZoneLabel(timeZone);
  const streakNotice = hasStreakNotice(time);
  const timeDescription = [zoneLabel && "reminder-time-zone", streakNotice && "reminder-time-help"]
    .filter(Boolean)
    .join(" ");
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
            {zoneLabel && (
              <span
                id="reminder-time-zone"
                className="text-muted-foreground text-[0.8125rem] leading-[1.4]"
              >
                {zoneLabel}
              </span>
            )}
            {streakNotice && (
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
              aria-describedby={timeDescription || undefined}
              className="w-24.5 flex-none text-base font-bold data-[size=default]:h-11.5"
            >
              <SelectValue />
            </SelectTrigger>
            <SelectContent
              alignItemWithTrigger={false}
              align="end"
              className="max-h-[min(15.75rem,var(--available-height))] w-34 min-w-34 [scrollbar-width:thin] [scrollbar-color:var(--input)_transparent] p-1.5"
            >
              {TIME_OPTIONS.map((option) => (
                // A margem de rolagem faz a lista abrir com o horário atual no meio.
                <SelectItem
                  key={option.value}
                  value={option.value}
                  className="data-[selected]:bg-secondary data-[selected]:text-primary h-10 pl-3 text-base font-medium data-[selected]:scroll-my-25 data-[selected]:font-bold"
                >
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
              <Button
                type="button"
                variant="outline"
                className="font-heading w-full border-2 text-[0.9375rem]"
                onClick={onActivate}
              >
                Ativar neste celular
              </Button>
            )
          }
        />
      )}
    </>
  );
}
