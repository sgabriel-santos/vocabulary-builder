import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { BellIcon, CheckIcon, PlusIcon, UploadIcon } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { BalloonArt } from "@/components/feedback/BalloonArt";
import { Button, buttonVariants } from "@/components/ui/button";
import { languagesQueryOptions } from "@/features/languages/useLanguages";
import { ACTIVATION_ERROR, formatHour } from "@/features/reminders/format";
import { remindersQueryOptions } from "@/features/reminders/queries";
import { useDevice } from "@/features/reminders/useDevice";

const STEPS = [
  { title: "Adicione um termo", text: "Uma palavra ou expressão que você viu por aí." },
  { title: "A IA prepara o resto", text: "Tradução, frases de exemplo e áudio, em instantes." },
  { title: "Revise um pouco por dia", text: "O app escolhe a hora certa de mostrar cada termo." },
];

/** "Me lembre mais tarde" (RF-001). Não conta como oferta (RN-011). */
function RemindLater() {
  const reminders = useQuery(remindersQueryOptions()).data;
  const device = useDevice();
  const [activated, setActivated] = useState(false);
  if (!reminders) return null;

  if (activated) {
    const day = reminders.next_reminder === "today" ? "Hoje" : "Amanhã";
    return (
      <p
        role="status"
        className="bg-success-soft text-success-text flex w-full items-center gap-2.5 rounded-[0.875rem] px-3.5 py-3 text-sm"
      >
        <CheckIcon aria-hidden="true" className="size-5 shrink-0" />
        <span>
          <b>Combinado!</b> {day} às {formatHour(reminders.reminder_time)} a gente te lembra.
        </span>
      </p>
    );
  }

  const publicKey = reminders.vapid_public_key;
  if (!publicKey || !reminders.first_word_available || reminders.status === "off") return null;
  if (device.status !== "inactive") return null;

  return (
    <Button
      variant="ghost"
      className="text-primary hover:text-primary w-full text-[0.9375rem]"
      onClick={() => {
        void device.activate(publicKey).then((result) => {
          if (result === "active") setActivated(true);
          else if (result === "failed") toast.error(ACTIVATION_ERROR);
        });
      }}
    >
      <BellIcon aria-hidden="true" />
      Me lembre mais tarde
    </Button>
  );
}

/** Início de uma conta sem termos no idioma ativo (FRD §7.1). */
export function FirstSteps() {
  const languages = useQuery(languagesQueryOptions()).data;
  const name = languages?.studying.find(({ language }) => language === languages.active)?.name;

  return (
    <section className="bg-card grid grid-cols-[auto_minmax(0,1fr)] items-center gap-x-3 gap-y-2.5 rounded-xl border p-4.5 lg:gap-x-8 lg:gap-y-3.5 lg:p-7">
      <BalloonArt icon={PlusIcon} badge={CheckIcon} className="size-19 lg:row-span-3 lg:size-50" />
      <h2 className="font-heading text-[1.375rem] leading-tight font-bold lg:text-[1.625rem]">
        Vamos montar seu vocabulário{name && ` em ${name.toLowerCase()}`}
      </h2>
      <ol className="col-span-full divide-y lg:col-span-1 lg:col-start-2">
        {STEPS.map(({ title, text }, index) => (
          <li key={title} className="flex gap-3 py-3">
            <span
              aria-hidden="true"
              className="bg-secondary text-primary font-heading flex size-8 shrink-0 items-center justify-center rounded-full font-bold"
            >
              {index + 1}
            </span>
            <span className="leading-[1.45]">
              <span className="block text-[0.9375rem] font-bold">{title}</span>
              <span className="text-muted-foreground block text-sm leading-[1.45]">{text}</span>
            </span>
          </li>
        ))}
      </ol>
      <div className="col-span-full flex flex-col gap-2.5 sm:flex-row sm:flex-wrap lg:col-span-1 lg:col-start-2">
        <Link to="/capture" className={buttonVariants({ size: "lg" })}>
          <PlusIcon aria-hidden="true" />
          Adicionar primeiro termo
        </Link>
        <Link to="/import" className={buttonVariants({ variant: "outline", size: "lg" })}>
          <UploadIcon aria-hidden="true" className="text-primary" />
          Importar uma lista
        </Link>
        <RemindLater />
      </div>
    </section>
  );
}
