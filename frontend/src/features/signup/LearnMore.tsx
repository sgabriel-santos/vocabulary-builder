import { Dialog as DialogPrimitive } from "@base-ui/react/dialog";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogOverlay, DialogPortal, DialogTrigger } from "@/components/ui/dialog";
import type { Language } from "@/features/languages/languages";
import { useCloseOnBack } from "@/lib/useCloseOnBack";

import { LEARN_MORE_EXAMPLES, type LearnMoreTopic } from "./learn-more-content";

const TITLES: Record<LearnMoreTopic, string> = {
  level: "O que o nível muda",
  interests: "O que os interesses mudam",
};

function Examples({ topic, language }: { topic: LearnMoreTopic; language: Language }) {
  return (
    <div className="bg-background flex flex-col gap-3.5 rounded-lg p-3.5">
      {LEARN_MORE_EXAMPLES[topic][language].map(({ label, sentence, translation }, index) => (
        <div key={label} className="flex flex-col gap-0.5">
          <p
            className={`text-[0.8125rem] font-bold ${index === 1 ? "text-primary" : "text-muted-foreground"}`}
          >
            {label}
          </p>
          <p lang={language} className="text-base">
            {sentence[0]}
            <mark className="bg-highlight rounded-[4px] px-[3px] text-inherit">{sentence[1]}</mark>
            {sentence[2]}
          </p>
          <p className="text-muted-foreground text-sm">{translation}</p>
        </div>
      ))}
    </div>
  );
}

/** O link "Saiba mais" e o painel que ele abre (RF-003, RF-004). */
export function LearnMore({ topic, language }: { topic: LearnMoreTopic; language: Language }) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  useCloseOnBack(open, () => {
    setOpen(false);
  });

  return (
    <Dialog
      open={open}
      onOpenChange={setOpen}
      // No toque fora, o Base UI não devolve o foco em navegadores sem `preventScroll`.
      onOpenChangeComplete={(next) => {
        if (!next) trigger.current?.focus({ preventScroll: true });
      }}
    >
      <DialogTrigger
        ref={trigger}
        className="text-primary focus-visible:ring-ring relative rounded-sm font-bold underline underline-offset-3 outline-none after:absolute after:-inset-2 focus-visible:ring-3"
      >
        Saiba mais
      </DialogTrigger>
      <DialogPortal>
        <DialogOverlay className="bg-foreground/50 supports-backdrop-filter:backdrop-blur-none" />
        <DialogPrimitive.Popup className="bg-popover text-popover-foreground data-open:animate-in data-open:slide-in-from-bottom data-closed:animate-out data-closed:slide-out-to-bottom lg:data-open:fade-in-0 lg:data-closed:fade-out-0 lg:data-open:slide-in-from-bottom-0 lg:data-closed:slide-out-to-bottom-0 fixed inset-x-0 bottom-0 z-50 flex max-h-dvh flex-col gap-4 overflow-y-auto rounded-t-[1.75rem] px-5 pt-6 pb-[calc(1.75rem+env(safe-area-inset-bottom))] duration-200 outline-none motion-reduce:animate-none lg:inset-x-auto lg:top-1/2 lg:bottom-auto lg:left-1/2 lg:w-115 lg:-translate-x-1/2 lg:-translate-y-1/2 lg:rounded-[1.5rem]">
          <DialogPrimitive.Title className="font-heading text-[1.375rem] leading-tight font-bold">
            {TITLES[topic]}
          </DialogPrimitive.Title>
          {topic === "level" ? (
            <>
              <div className="text-muted-foreground flex flex-col text-[0.9375rem]">
                <h3 className="text-foreground mb-1 leading-[1.3] font-bold">
                  Explicação dos termos
                </h3>
                <p>
                  <b className="text-foreground">A1 e A2:</b> em português.
                </p>
                <p>
                  <b className="text-foreground">B1 em diante:</b> no idioma que você estuda.
                </p>
              </div>
              <div className="flex flex-col gap-2">
                <h3 className="text-[0.9375rem] leading-[1.3] font-bold">Frases de exemplo</h3>
                <p className="text-muted-foreground -mt-1 text-[0.9375rem]">
                  Quanto maior o nível, mais avançado é o vocabulário das frases. Veja o mesmo termo
                  em dois níveis:
                </p>
                <Examples topic={topic} language={language} />
              </div>
              <p className="text-muted-foreground text-sm">
                Você pode adicionar qualquer termo, seja qual for o seu nível.
              </p>
            </>
          ) : (
            <>
              <p className="text-muted-foreground text-base">
                O mesmo termo ganha frases sobre o que você gosta:
              </p>
              <Examples topic={topic} language={language} />
              <p className="text-muted-foreground text-sm">
                O tema só entra quando combina com o termo. Dá para mudar os interesses depois.
              </p>
            </>
          )}
          <DialogPrimitive.Close render={<Button size="lg" className="w-full" />}>
            Entendi
          </DialogPrimitive.Close>
        </DialogPrimitive.Popup>
      </DialogPortal>
    </Dialog>
  );
}
