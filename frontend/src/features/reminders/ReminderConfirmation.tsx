import { CheckIcon } from "lucide-react";
import type { ReactNode } from "react";

/** Aviso verde de lembrete ativado, no Início e no fim da sessão. */
export function ReminderConfirmation({ children }: { children: ReactNode }) {
  return (
    <p
      role="status"
      className="bg-success-soft text-success-text flex w-full items-center gap-3 rounded-lg px-3.5 py-3 text-left text-sm leading-[1.4]"
    >
      <CheckIcon aria-hidden="true" strokeWidth={2.6} className="size-5.5 shrink-0" />
      <span className="flex-1">
        <b className="block text-[0.9375rem]">Combinado!</b> {children}
      </span>
    </p>
  );
}
