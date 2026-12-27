import { Dialog as DialogPrimitive } from "@base-ui/react/dialog";
import { BellIcon, CheckIcon } from "lucide-react";
import type { RefObject } from "react";

import { BalloonArt } from "@/components/feedback/BalloonArt";
import { Button } from "@/components/ui/button";
import { Dialog, DialogOverlay, DialogPortal } from "@/components/ui/dialog";
import { days } from "@/features/progress/streak-text";

import { ACTIVATION_ERROR, formatHour, hasStreakNotice } from "./format";
import type { ReminderOfferKind } from "./useReminderOffer";

function title(kind: ReminderOfferKind, streak: number): string {
  if (kind === "first") return "Quer um lembrete amanhã?";
  if (kind === "second") return `${days(streak)} seguidos! Quer ajuda para manter?`;
  return "Quer os lembretes neste celular também?";
}

function body(kind: ReminderOfferKind, time: string): string {
  const hour = formatHour(time);
  if (kind === "second") {
    const streak = hasStreakNotice(time) ? ", e às 21h30 se a ofensiva estiver em risco" : "";
    return `A gente avisa às ${hour} se você ainda não tiver estudado${streak}.`;
  }
  const streak = hasStreakNotice(time)
    ? " Se a ofensiva estiver em risco, mais um aviso às 21h30."
    : "";
  return `Às ${hour}, só se você ainda não tiver estudado.${streak}`;
}

interface ReminderOfferPanelProps {
  open: boolean;
  kind: ReminderOfferKind;
  time: string;
  streak: number;
  waiting: boolean;
  failed: boolean;
  /** O painel abre sozinho: não há elemento anterior para onde o foco voltar. */
  returnFocus: RefObject<HTMLElement | null>;
  onAccept: () => void;
  onDismiss: () => void;
}

export function ReminderOfferPanel({
  open,
  kind,
  time,
  streak,
  waiting,
  failed,
  returnFocus,
  onAccept,
  onDismiss,
}: ReminderOfferPanelProps) {
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) onDismiss();
      }}
    >
      <DialogPortal>
        <DialogOverlay className="bg-foreground/50 supports-backdrop-filter:backdrop-blur-none" />
        <DialogPrimitive.Popup
          finalFocus={returnFocus}
          className="bg-popover text-popover-foreground data-open:animate-in data-open:slide-in-from-bottom data-closed:animate-out data-closed:slide-out-to-bottom fixed inset-x-0 bottom-0 z-50 mx-auto flex max-h-dvh w-full max-w-140 flex-col items-center gap-3.5 overflow-y-auto rounded-t-[1.5rem] px-5 pt-5.5 pb-[calc(1.125rem+env(safe-area-inset-bottom))] text-center duration-200 outline-none motion-reduce:animate-none"
        >
          <BalloonArt icon={BellIcon} badge={CheckIcon} className="size-23 lg:size-23" />
          <DialogPrimitive.Title className="font-heading text-2xl leading-tight font-bold">
            {title(kind, streak)}
          </DialogPrimitive.Title>
          <DialogPrimitive.Description className="text-muted-foreground text-base">
            {body(kind, time)}
          </DialogPrimitive.Description>
          {failed && (
            <p role="alert" className="text-danger-text text-sm leading-[1.4] font-semibold">
              {ACTIVATION_ERROR}
            </p>
          )}
          <div className="flex w-full flex-col gap-2 pt-1">
            <Button size="lg" className="w-full" disabled={waiting} onClick={onAccept}>
              {waiting ? "Aguardando permissão…" : "Quero o lembrete"}
            </Button>
            <Button
              variant="ghost"
              className="text-primary hover:text-primary font-heading h-12 w-full text-base"
              onClick={onDismiss}
            >
              Agora não
            </Button>
          </div>
          <p className="text-muted-foreground text-[0.8125rem]">
            Dá para mudar o horário ou desligar nas configurações.
          </p>
        </DialogPrimitive.Popup>
      </DialogPortal>
    </Dialog>
  );
}
