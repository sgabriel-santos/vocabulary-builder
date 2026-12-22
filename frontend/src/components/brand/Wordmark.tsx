import { Logo } from "@/components/brand/Logo";
import { cn } from "@/lib/utils";

export function Wordmark({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <Logo decorative />
      <span className="font-heading text-[1.375rem] font-bold tracking-[-0.03em]">nexo</span>
    </span>
  );
}
