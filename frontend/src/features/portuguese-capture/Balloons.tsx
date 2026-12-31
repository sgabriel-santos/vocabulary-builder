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
        className="bg-primary text-primary-foreground after:bg-primary relative max-w-52.5 self-start rounded-[1.25rem] px-5 py-3.5 text-[1.375rem] font-bold after:absolute after:-bottom-[11px] after:left-5 after:h-3.5 after:w-4.5 after:[clip-path:polygon(0_0,100%_0,11%_93%)] lg:text-[1.625rem]"
      >
        <span className="block truncate leading-[1.3]">{text.trim() || EXAMPLE}</span>
      </p>
      <div
        aria-hidden="true"
        data-testid="answer-balloon"
        className={cn(
          "bg-coral after:bg-coral font-heading text-foreground relative flex h-15 w-26 items-center justify-center gap-2 self-end rounded-[1.25rem] text-[1.75rem] font-bold after:absolute after:right-5 after:-bottom-[11px] after:h-3.5 after:w-4.5 after:[clip-path:polygon(0_0,100%_0,89%_93%)]",
          searching && "motion-safe:animate-balloon-float",
        )}
      >
        {searching
          ? DOT_DELAYS.map((delay) => (
              <span
                key={delay}
                className={cn(
                  "motion-safe:animate-typing-dot bg-foreground size-2.5 rounded-full",
                  delay,
                )}
              />
            ))
          : "?"}
      </div>
    </div>
  );
}
