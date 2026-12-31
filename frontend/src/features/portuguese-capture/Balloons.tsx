import { cn } from "@/lib/utils";

const EXAMPLE = "olá";
const DOT_DELAYS = [
  "",
  "motion-safe:[animation-delay:160ms]",
  "motion-safe:[animation-delay:320ms]",
];

/** Os balões do logo: o texto digitado e a resposta que ainda falta. */
export function Balloons({ text, searching }: { text: string; searching: boolean }) {
  return (
    <div className="mx-auto flex w-62.5 flex-col gap-3.5">
      <p
        lang="pt-BR"
        className="bg-primary text-primary-foreground after:bg-primary relative max-w-52.5 self-start rounded-[1.25rem] px-5 py-3.5 text-[1.375rem] font-bold after:absolute after:-bottom-2 after:left-4 after:size-4 after:[clip-path:polygon(0_0,100%_0,0_100%)] lg:text-[1.625rem]"
      >
        <span className="block truncate">{text.trim() || EXAMPLE}</span>
      </p>
      <div
        aria-hidden="true"
        data-testid="answer-balloon"
        className={cn(
          "bg-coral after:bg-coral relative flex h-15 w-26 items-center justify-center gap-1.5 self-end rounded-[1.25rem] text-[1.625rem] font-bold text-white after:absolute after:right-4 after:-bottom-2 after:size-4 after:[clip-path:polygon(0_0,100%_0,100%_100%)]",
          searching && "motion-safe:animate-balloon-float",
        )}
      >
        {searching
          ? DOT_DELAYS.map((delay) => (
              <span
                key={delay}
                className={cn(
                  "motion-safe:animate-typing-dot size-2.5 rounded-full bg-white",
                  delay,
                )}
              />
            ))
          : "?"}
      </div>
    </div>
  );
}
