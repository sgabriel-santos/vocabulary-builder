import type { ReactNode } from "react";

import type { components } from "@/api/schema";

/** Frase escrita pelo usuário, no topo da avaliação e de cada tentativa. */
export function SentenceCard({
  title,
  text,
  language,
  children,
}: {
  title: string;
  text: string;
  language?: components["schemas"]["Language"];
  children?: ReactNode;
}) {
  return (
    <div className="bg-card flex flex-col items-start gap-1.5 rounded-xl border p-4">
      <p className="text-muted-foreground text-xs font-bold tracking-wider uppercase">{title}</p>
      <p className="text-base leading-[1.55] break-words whitespace-pre-wrap" lang={language}>
        {text}
      </p>
      {children}
    </div>
  );
}
